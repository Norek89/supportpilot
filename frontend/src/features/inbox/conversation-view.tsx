"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowLeft, Bot, FileText, Hand, Info, Send, Undo2, XCircle } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { TicketPanel } from "@/features/tickets/ticket-panel";
import { api } from "@/lib/api/client";
import type { ConversationDetail } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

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
              <ArrowLeft aria-hidden="true" className="inline size-3" /> {t("back")}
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
                  <Hand aria-hidden="true" />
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
                  <Undo2 aria-hidden="true" />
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
                <XCircle aria-hidden="true" />
                {t("close")}
              </Button>
            </div>
          )}
        </header>

        <ol
          ref={log}
          aria-live="polite"
          className="flex flex-1 flex-col gap-3 overflow-y-auto bg-slate-50 p-4 sm:p-6"
        >
          {messages.map((m) =>
            m.sender === "system" ? (
              <li
                key={m.id}
                className="inline-flex max-w-[90%] items-center gap-1.5 self-center rounded-full bg-surface px-3 py-1 text-xs text-slate-600 ring-1 ring-slate-200"
              >
                <Info aria-hidden="true" className="size-3.5 shrink-0" />
                <span className="whitespace-pre-line">{m.content}</span>
              </li>
            ) : (
              <li
                key={m.id}
                className={cn(
                  "max-w-[80%] rounded-2xl px-4 py-2.5 text-sm",
                  m.sender === "operator"
                    ? "self-end rounded-br-md bg-brand-600 text-white"
                    : m.sender === "bot"
                      ? "self-start rounded-bl-md bg-brand-50 text-slate-900"
                      : "self-start rounded-bl-md bg-surface text-slate-900 ring-1 ring-slate-200",
                )}
              >
                <p
                  className={cn(
                    "mb-0.5 flex items-center gap-1 text-[11px] font-medium",
                    m.sender === "operator" ? "text-white/80" : "text-slate-500",
                  )}
                >
                  {m.sender === "bot" && <Bot aria-hidden="true" className="size-3.5" />}
                  {m.author_name ?? t(`senders.${m.sender}`)}
                  {m.created_at &&
                    ` · ${format.dateTime(new Date(m.created_at), { timeStyle: "short" })}`}
                </p>
                <p className="whitespace-pre-line">{m.content}</p>
                {m.sources.length > 0 && (
                  <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={t("sources")}>
                    {m.sources.map((s, i) => (
                      <li
                        key={`${s.title}-${i}`}
                        className="inline-flex items-center gap-1 rounded-md bg-surface px-2 py-0.5 text-[11px] text-brand-700 ring-1 ring-slate-200"
                      >
                        <FileText aria-hidden="true" className="size-3" />
                        {s.title}
                        {s.score !== undefined &&
                          ` · ${format.number(s.score, { style: "percent", maximumFractionDigits: 0 })}`}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ),
          )}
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
                  className="block w-full resize-none rounded-xl border-0 bg-surface px-3 py-2.5 text-sm text-slate-900 shadow-sm ring-1 ring-slate-200 ring-inset placeholder:text-slate-400 focus:ring-2 focus:ring-brand-600"
                />
                <Button type="submit" loading={busy} disabled={!reply.trim()}>
                  <Send aria-hidden="true" />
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
