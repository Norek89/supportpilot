import uuid
from datetime import date, datetime

from pydantic import BaseModel


class DailyPoint(BaseModel):
    day: date
    conversations: int
    handed_over: int


class DashboardStats(BaseModel):
    period_days: int
    conversations: int
    # Conversations that never needed a human (no ticket).
    automated: int
    handed_over: int
    # automated / conversations; None while there are no conversations.
    resolution_rate: float | None
    bot_answers: int
    knowledge_gaps: int
    open_tickets: int
    waiting: int
    # Median time from handover to the first operator reply (tickets of the period).
    first_response_median_seconds: float | None
    handover_reasons: dict[str, int]
    daily: list[DailyPoint]


class GapGroup(BaseModel):
    # Most recent gap of the group; resolving it resolves the whole group.
    id: uuid.UUID
    question: str
    reason: str
    occurrences: int
    last_asked_at: datetime


class GapList(BaseModel):
    items: list[GapGroup]
    total_open: int


class GapResolved(BaseModel):
    resolved: int
