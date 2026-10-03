"""Company dashboard: key figures, daily trend and knowledge gaps.

Everything is computed from existing data (no counters to keep in sync):
- a conversation counts as "handed over" when it has a ticket (created on every handover or
  takeover, one per conversation), otherwise as automated;
- the first response time is measured from ticket creation to the first operator message.

All queries run in the tenant session (RLS) and filter by ``company_id`` explicitly as well.
"""

import uuid
from typing import Any

from sqlalchemy import text

from app.core.errors import NotFound
from app.db import TenantSession
from app.modules.analytics.schemas import DailyPoint, DashboardStats, GapGroup, GapList

# Day boundaries follow German local time (the product targets German companies).
TIMEZONE = "Europe/Berlin"

# Start of the period: local midnight ``days - 1`` days ago, as timestamptz.
_PERIOD_START = (
    f"((date_trunc('day', now() AT TIME ZONE '{TIMEZONE}') - make_interval(days => :days - 1))"
    f" AT TIME ZONE '{TIMEZONE}')"
)

# The SQL below interpolates only these module constants; values are always bound parameters.

# Grouping key for similar questions: case, whitespace and punctuation are ignored.
_GAP_KEY = "btrim(lower(regexp_replace({col}, '[[:space:][:punct:]]+', ' ', 'g')))"

_DAILY_SQL = text(f"""
WITH conv AS (
    SELECT (c.started_at AT TIME ZONE '{TIMEZONE}')::date AS day,
           EXISTS (
               SELECT 1 FROM tickets t
               WHERE t.conversation_id = c.id AND t.company_id = :company_id
           ) AS handed_over
    FROM conversations c
    WHERE c.company_id = :company_id AND c.started_at >= {_PERIOD_START}
)
SELECT d::date AS day,
       count(conv.day) AS conversations,
       count(conv.day) FILTER (WHERE conv.handed_over) AS handed_over
FROM generate_series(
         date_trunc('day', now() AT TIME ZONE '{TIMEZONE}') - make_interval(days => :days - 1),
         date_trunc('day', now() AT TIME ZONE '{TIMEZONE}'),
         interval '1 day'
     ) AS d
LEFT JOIN conv ON conv.day = d::date
GROUP BY d
ORDER BY d
""")  # noqa: S608

_FIGURES_SQL = text(f"""
SELECT
    (SELECT count(*) FROM messages m
      WHERE m.company_id = :company_id AND m.sender = 'bot'
        AND m.created_at >= {_PERIOD_START}) AS bot_answers,
    (SELECT count(*) FROM knowledge_gaps g
      WHERE g.company_id = :company_id AND g.created_at >= {_PERIOD_START}) AS knowledge_gaps,
    (SELECT count(*) FROM tickets t
      WHERE t.company_id = :company_id AND t.status IN ('open', 'pending')) AS open_tickets,
    (SELECT count(*) FROM conversations c
      WHERE c.company_id = :company_id AND c.status = 'waiting_for_human') AS waiting,
    (SELECT percentile_cont(0.5) WITHIN GROUP (
                ORDER BY extract(epoch FROM fr.first_reply - t.created_at))
       FROM tickets t
       CROSS JOIN LATERAL (
           SELECT min(m.created_at) AS first_reply FROM messages m
           WHERE m.company_id = :company_id AND m.conversation_id = t.conversation_id
             AND m.sender = 'operator' AND m.created_at >= t.created_at
       ) fr
      WHERE t.company_id = :company_id AND t.created_at >= {_PERIOD_START}
        AND fr.first_reply IS NOT NULL) AS first_response_median
""")  # noqa: S608

_REASONS_SQL = text(f"""
SELECT t.reason, count(*) FROM tickets t
WHERE t.company_id = :company_id AND t.created_at >= {_PERIOD_START}
GROUP BY t.reason
""")  # noqa: S608

_GAPS_SQL = text(f"""
SELECT (array_agg(g.id ORDER BY g.created_at DESC))[1] AS id,
       (array_agg(g.question ORDER BY g.created_at DESC))[1] AS question,
       (array_agg(g.reason ORDER BY g.created_at DESC))[1] AS reason,
       count(*) AS occurrences,
       max(g.created_at) AS last_asked_at
FROM knowledge_gaps g
WHERE g.company_id = :company_id AND g.status = 'open'
GROUP BY {_GAP_KEY.format(col="g.question")}
ORDER BY occurrences DESC, last_asked_at DESC
LIMIT :limit
""")  # noqa: S608

_OPEN_GAPS_SQL = text(
    "SELECT count(*) FROM knowledge_gaps WHERE company_id = :company_id AND status = 'open'"
)

_RESOLVE_GROUP_SQL = text(f"""
UPDATE knowledge_gaps SET status = 'resolved'
WHERE company_id = :company_id AND status = 'open'
  AND {_GAP_KEY.format(col="question")} = (
      SELECT {_GAP_KEY.format(col="question")} FROM knowledge_gaps
      WHERE id = :gap_id AND company_id = :company_id
  )
""")  # noqa: S608

_GAP_EXISTS_SQL = text(
    "SELECT 1 FROM knowledge_gaps WHERE id = :gap_id AND company_id = :company_id"
)


class DashboardService:
    def __init__(self, session: TenantSession) -> None:
        self.session = session

    async def stats(self, company_id: uuid.UUID, days: int) -> DashboardStats:
        params: dict[str, Any] = {"company_id": company_id, "days": days}
        daily = [
            DailyPoint(day=row.day, conversations=row.conversations, handed_over=row.handed_over)
            for row in await self.session.execute(_DAILY_SQL, params)
        ]
        figures = (await self.session.execute(_FIGURES_SQL, params)).one()
        reasons = {
            reason: int(count) for reason, count in await self.session.execute(_REASONS_SQL, params)
        }
        conversations = sum(p.conversations for p in daily)
        handed_over = sum(p.handed_over for p in daily)
        automated = conversations - handed_over
        median = figures.first_response_median
        return DashboardStats(
            period_days=days,
            conversations=conversations,
            automated=automated,
            handed_over=handed_over,
            resolution_rate=round(automated / conversations, 4) if conversations else None,
            bot_answers=figures.bot_answers,
            knowledge_gaps=figures.knowledge_gaps,
            open_tickets=figures.open_tickets,
            waiting=figures.waiting,
            first_response_median_seconds=float(median) if median is not None else None,
            handover_reasons=reasons,
            daily=daily,
        )

    async def gaps(self, company_id: uuid.UUID, limit: int) -> GapList:
        params = {"company_id": company_id, "limit": limit}
        items = [
            GapGroup(
                id=row.id,
                question=row.question,
                reason=row.reason,
                occurrences=row.occurrences,
                last_asked_at=row.last_asked_at,
            )
            for row in await self.session.execute(_GAPS_SQL, params)
        ]
        total = await self.session.scalar(_OPEN_GAPS_SQL, params)
        return GapList(items=items, total_open=int(total or 0))

    async def resolve_gap(self, company_id: uuid.UUID, gap_id: uuid.UUID) -> int:
        """Marks the gap and all open gaps with the same question as resolved."""
        params = {"company_id": company_id, "gap_id": gap_id}
        if await self.session.scalar(_GAP_EXISTS_SQL, params) is None:
            raise NotFound()
        result = await self.session.execute(_RESOLVE_GROUP_SQL, params)
        return int(getattr(result, "rowcount", 0) or 0)
