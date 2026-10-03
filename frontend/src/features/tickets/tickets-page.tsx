"use client";

import { useCallback, useEffect, useState } from "react";
import { useFormatter, useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { Ticket, TicketStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

const STATUS_STYLE: Record<TicketStatus, string> = {
  open: "bg-amber-50 text-amber-800",
  pending: "bg-brand-50 text-brand-700",
  resolved: "bg-emerald-50 text-emerald-700",
};

export function TicketsPage() {
  const t = useTranslations("app.tickets");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const [status, setStatus] = useState<TicketStatus | "all">("open");
  const [mine, setMine] = useState(false);
  const [items, setItems] = useState<Ticket[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    const query = new URLSearchParams({ mine: String(mine) });
    if (status !== "all") query.set("status", status);
    return api.get<{ items: Ticket[] }>(`/api/v1/tickets?${query}`).then(
      (data) => setItems(data.items),
      (err: unknown) => setError(errorMessage(err)),
    );
  }, [status, mine, errorMessage]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("subtitle")} />
      {error && (
        <Alert tone="error" className="mb-4">
          {error}
        </Alert>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-4">
        <div role="tablist" aria-label={t("status")} className="flex flex-wrap gap-1">
          {(["open", "pending", "resolved", "all"] as const).map((s) => (
            <button
              key={s}
              role="tab"
              aria-selected={status === s}
              onClick={() => setStatus(s)}
              className={cn(
                "rounded-full px-3 py-1 text-xs font-medium",
                status === s
                  ? "bg-brand-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200",
              )}
            >
              {s === "all" ? t("filterAll") : t(`statuses.${s}`)}
            </button>
          ))}
        </div>
        <Checkbox label={t("mine")} checked={mine} onChange={(e) => setMine(e.target.checked)} />
      </div>
      <Card className="overflow-hidden">
        {items === null ? (
          <div className="flex justify-center p-10">
            <Spinner className="size-6 text-brand-600" />
          </div>
        ) : items.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">{t("empty")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold tracking-wide text-slate-600 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t("number")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("subject")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("status")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("assignee")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("created")}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t("conversation")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((ticket) => (
                  <tr key={ticket.id}>
                    <td className="px-4 py-3 font-medium text-slate-900">#{ticket.number}</td>
                    <td className="max-w-xs truncate px-4 py-3 text-slate-800">{ticket.subject}</td>
                    <td className="px-4 py-3">
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-0.5 text-xs font-medium",
                          STATUS_STYLE[ticket.status],
                        )}
                      >
                        {t(`statuses.${ticket.status}`)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{ticket.assignee_name ?? "—"}</td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-600">
                      {format.dateTime(new Date(ticket.created_at), {
                        dateStyle: "short",
                        timeStyle: "short",
                      })}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={{ pathname: "/inbox", query: { c: ticket.conversation_id } }}
                        className="font-medium text-brand-700 hover:underline"
                      >
                        {t("open")}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
