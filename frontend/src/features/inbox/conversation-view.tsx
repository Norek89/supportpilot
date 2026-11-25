"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useFormatter, useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { TicketPanel } from "@/features/tickets/ticket-panel";
import { api } from "@/lib/api/client";
import type { ConversationDetail, InboxMessage } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

const BUBBLE: Record<InboxMessage["sender"], string> = {
  visitor: "self-start bg-surface ring-1 ring-slate-200",
  bot: "self-end bg-brand-50 text-slate-900",
  operator: "self-end bg-brand-600 text-white",
  system: "self-center bg-amber-50 text-amber-900 text-xs",
};

export function ConversationView({
  detail,
  onReload,
  onBack,
}: {
  detail: ConversationDetail;
  onReload: () => Promise<void>;
  onBack: () => void;
}) {
  const t = useTranslations("app.inbox");
  const confirm = useConfirm();
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const log = useRef<HTMLOListElement>(null);

  const { conversation, messages, ticket } = detail;
  const closed = conversation.status === "closed";
  const mine = conversation.status === "human" && conversation.assigned_user_id === me.id;
  const base = `/api/v1/inbox/conversations/${conversation.id}`;

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages.length]);

  async function act(path: string, body?: unknown) {
    setBusy(true);
    setError(null);
    try {
      await api.post(`${base}${path}`, body);
      await onReload();
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function send(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const content = reply.trim();
    if (!content || busy) return;
    if (await act("/messages", { content })) setReply("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send();
    }
  }

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_280px]">
      <Card className="flex min-h-[70vh] flex-col overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-4">
          <div className="min-w-0">
            <button
              type="button"
              onClick={onBack}
              className="mb-1 text-xs font-medium text-brand-700 hover:underline lg:hidden"
            >
              ← {t("back")}
            </button>
            <h2 className="truncate text-base font-semibold text-slate-900">
              {ticket
                ? `#${ticket.number} · ${ticket.subject}`
                : t(`status.${conversation.status}`)}
            </h2>
            <p className="text-xs text-slate-500">
              {t(`status.${conversation.status}`)}
              {conversation.handover_reason &&
                ` · ${t.has(`reasons.${conversation.handover_reason}` as never) ? t(`reasons.${conversation.handover_reason}` as never) : conversation.handover_reason}`}
              {" · "}
              {conversation.assignee_name
                ? t("assignedTo", { name: conversation.assignee_name })
                : t("unassigned")}
            </p>
          </div>
          {!closed && (
            <div className="flex flex-wrap gap-2">
              {!mine && (
                <Button size="sm" onClick={() => void act("/takeover")} disabled={busy}>
                  {t("takeover")}
                </Button>
              )}
              {conversation.status !== "bot" && (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void act("/release")}
                  disabled={busy}
                >
                  {t("release")}
                </Button>
              )}
              <Button
                size="sm"
                variant="danger"
                disabled={busy}
                onClick={() => {
                  void confirm({ title: t("confirmClose"), danger: true }).then(
                    (ok) => ok && act("/close"),
                  );
                }}
              >
                {t("close")}
              </Button>
            </div>
          )}
        </header>

        <ol
          ref={log}
          aria-live="polite"
          className="flex flex-1 flex-col gap-3 overflow-y-auto bg-slate-50 p-4"
        >
          {messages.map((m) => (
            <li
              key={m.id}
              className={cn("max-w-[80%] rounded-xl px-3 py-2 text-sm", BUBBLE[m.sender])}
            >
              {m.sender !== "system" && (
                <p className="mb-0.5 text-[11px] font-semibold opacity-70">
                  {m.author_name ?? t(`senders.${m.sender}`)}
                  {m.created_at &&
                    ` · ${format.dateTime(new Date(m.created_at), { timeStyle: "short" })}`}
                </p>
              )}
              <p className="whitespace-pre-line">{m.content}</p>
              {m.sources.length > 0 && (
                <p className="mt-1 text-[11px] opacity-70">
                  {t("sources")}:{" "}
                  {m.sources
                    .map(
                      (s) =>
                        `${s.title}${s.score !== undefined ? ` (${format.number(s.score, { style: "percent", maximumFractionDigits: 0 })})` : ""}`,
                    )
                    .join(", ")}
                </p>
              )}
            </li>
          ))}
        </ol>

        <footer className="border-t border-slate-200 p-3">
          {error && (
            <Alert tone="error" className="mb-2">
              {error}
            </Alert>
          )}
          {closed ? (
            <p className="text-sm text-slate-500">{t("closedHint")}</p>
          ) : (
            <form onSubmit={send} className="space-y-2">
              <label htmlFor="inbox-reply" className="sr-only">
                {t("reply")}
              </label>
              <div className="flex items-end gap-2">
                <textarea
                  id="inbox-reply"
                  value={reply}
                  onChange={(e) => setReply(e.target.value)}
                  onKeyDown={onKeyDown}
                  placeholder={t("replyPlaceholder")}
                  maxLength={4000}
                  rows={2}
                  className="block w-full resize-none rounded-lg border-0 px-3 py-2 text-sm shadow-sm ring-1 ring-slate-300 ring-inset focus:ring-2 focus:ring-brand-600"
                />
                <Button type="submit" loading={busy} disabled={!reply.trim()}>
                  {t("send")}
                </Button>
              </div>
              {!mine && <p className="text-xs text-slate-500">{t("takeoverHint")}</p>}
            </form>
          )}
        </footer>
      </Card>

      {ticket && (
        <Card className="h-fit p-4">
          <TicketPanel ticket={ticket} onChange={() => void onReload()} />
        </Card>
      )}
      {!ticket && busy && <Spinner className="size-5 text-brand-600" />}
    </div>
  );
}
