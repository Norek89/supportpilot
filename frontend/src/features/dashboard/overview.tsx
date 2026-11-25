"use client";

import { useCallback, useEffect, useState } from "react";
import { Bot, Clock, Hand, MessageSquare, Ticket, type LucideIcon } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useSession } from "@/features/session/session-provider";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { DashboardStats, KnowledgeGap } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

import { DailyChart } from "./daily-chart";
import { KnowledgeGaps } from "./knowledge-gaps";

const PERIODS = [7, 30, 90] as const;
type Period = (typeof PERIODS)[number];

function Tile({
  label,
  value,
  hint,
  Icon,
}: {
  label: string;
  value: string;
  hint?: string;
  Icon: LucideIcon;
}) {
  return (
    <Card className="relative p-4">
      <span
        aria-hidden="true"
        className="absolute top-4 right-4 flex size-8 items-center justify-center rounded-lg bg-brand-50 text-brand-700"
      >
        <Icon className="size-4" />
      </span>
      <p className="min-h-10 pr-10 text-sm font-medium text-slate-600">{label}</p>
      <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900 tabular-nums">
        {value}
      </p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </Card>
  );
}

export function Overview() {
  const t = useTranslations("app.dashboard");
  const tInbox = useTranslations("app.inbox");
  const reasonLabel = (reason: string) =>
    tInbox.has(`reasons.${reason}` as never) ? tInbox(`reasons.${reason}` as never) : reason;
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const isAdmin = me.role === "company_admin";

  const [period, setPeriod] = useState<Period>(30);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [gaps, setGaps] = useState<{ items: KnowledgeGap[]; total_open: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    () =>
      Promise.all([
        api.get<DashboardStats>(`/api/v1/dashboard/stats?days=${period}`),
        api.get<{ items: KnowledgeGap[]; total_open: number }>(
          "/api/v1/dashboard/knowledge-gaps?limit=20",
        ),
      ]).then(
        ([s, g]) => {
          setStats(s);
          setGaps(g);
          setError(null);
        },
        (err: unknown) => setError(errorMessage(err)),
      ),
    [period, errorMessage],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const percent = (value: number | null) =>
    value === null ? "–" : format.number(value, { style: "percent", maximumFractionDigits: 0 });
  const duration = (seconds: number | null) => {
    if (seconds === null) return "–";
    if (seconds < 90) return t("seconds", { count: Math.round(seconds) });
    if (seconds < 5400) return t("minutes", { count: Math.round(seconds / 60) });
    return t("hours", { count: Math.round(seconds / 3600) });
  };

  const steps = [
    { label: t("stepTeam"), href: "/team" as const, available: isAdmin },
    { label: t("stepKnowledge"), href: "/knowledge" as const, available: true },
    { label: t("stepWidget"), href: "/widget" as const, available: isAdmin },
  ];

  const reasons = stats ? Object.entries(stats.handover_reasons).sort(([, a], [, b]) => b - a) : [];

  return (
    <>
      <PageHeader
        title={t("welcome", { name: me.full_name ?? me.email })}
        subtitle={t("intro", { company: me.company.name })}
        actions={
          <div role="group" aria-label={t("period")} className="flex gap-1">
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                aria-pressed={period === p}
                onClick={() => setPeriod(p)}
                className={cn(
                  "rounded-full px-3 py-1 text-xs font-medium",
                  period === p
                    ? "bg-brand-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200",
                )}
              >
                {t("days", { count: p })}
              </button>
            ))}
          </div>
        }
      />
      {error && (
        <Alert tone="error" className="mb-4">
          {error}
        </Alert>
      )}

      {stats === null || gaps === null ? (
        !error && (
          <div role="status" aria-label={t("loading")} className="space-y-6">
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
              {Array.from({ length: 5 }, (_, i) => (
                <Skeleton key={i} className="h-28 rounded-2xl" />
              ))}
            </div>
            <Skeleton className="h-72 rounded-2xl" />
          </div>
        )
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Tile
              label={t("tiles.conversations")}
              value={format.number(stats.conversations)}
              Icon={MessageSquare}
            />
            <Tile
              label={t("tiles.resolutionRate")}
              value={percent(stats.resolution_rate)}
              hint={t("tiles.resolutionRateHint")}
              Icon={Bot}
            />
            <Tile
              label={t("tiles.handedOver")}
              value={format.number(stats.handed_over)}
              Icon={Hand}
            />
            <Tile
              label={t("tiles.openTickets")}
              value={format.number(stats.open_tickets)}
              hint={stats.waiting > 0 ? t("tiles.waiting", { count: stats.waiting }) : undefined}
              Icon={Ticket}
            />
            <Tile
              label={t("tiles.firstResponse")}
              value={duration(stats.first_response_median_seconds)}
              hint={t("tiles.firstResponseHint")}
              Icon={Clock}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
            <Card className="p-6">
              <h2 className="mb-4 text-base font-semibold text-slate-900">
                {t("chart.title", { count: period })}
              </h2>
              <DailyChart points={stats.daily} />
            </Card>
            <Card className="p-6">
              <h2 className="text-base font-semibold text-slate-900">{t("reasons.title")}</h2>
              {reasons.length === 0 ? (
                <p className="mt-4 text-sm text-slate-500">{t("reasons.empty")}</p>
              ) : (
                <ul className="mt-4 space-y-3">
                  {reasons.map(([reason, count]) => (
                    <li key={reason}>
                      <div className="flex justify-between gap-2 text-sm">
                        <span className="text-slate-700">{reasonLabel(reason)}</span>
                        <span className="font-medium text-slate-900 tabular-nums">{count}</span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-slate-100" aria-hidden="true">
                        <div
                          className="h-1.5 rounded-full bg-brand-600"
                          style={{ width: `${(count / stats.handed_over) * 100}%` }}
                        />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-6 text-xs text-slate-500">
                {t("reasons.botAnswers", { count: stats.bot_answers })}
              </p>
            </Card>
          </div>

          <Card className="p-6">
            <div className="mb-4">
              <h2 className="text-base font-semibold text-slate-900">
                {t("gaps.title")}
                {gaps.total_open > 0 && (
                  <span className="ml-2 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                    {gaps.total_open}
                  </span>
                )}
              </h2>
              <p className="mt-1 text-sm text-slate-600">{t("gaps.subtitle")}</p>
            </div>
            <KnowledgeGaps
              items={gaps.items}
              total={gaps.total_open}
              isAdmin={isAdmin}
              onChange={load}
            />
          </Card>

          {stats.conversations === 0 && (
            <Card className="p-6">
              <h2 className="text-base font-semibold text-slate-900">{t("nextStepsTitle")}</h2>
              <ol className="mt-4 divide-y divide-slate-100">
                {steps.map((step, index) => (
                  <li key={step.label} className="flex items-center gap-4 py-3">
                    <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-700">
                      {index + 1}
                    </span>
                    <span className="flex-1 text-sm text-slate-800">
                      {step.available ? (
                        <Link
                          href={step.href}
                          className="font-medium text-brand-700 hover:underline"
                        >
                          {step.label}
                        </Link>
                      ) : (
                        step.label
                      )}
                    </span>
                  </li>
                ))}
              </ol>
            </Card>
          )}
        </div>
      )}
    </>
  );
}
