"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useFormatter, useNow, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/field";
import { SkeletonList } from "@/components/ui/skeleton";
import { usePathname, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { ConversationDetail, InboxConversation, InboxMessage } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

import { ConversationView } from "./conversation-view";
import { useInboxEvents, type InboxEvent } from "./use-inbox-events";

const FILTERS = ["waiting", "active", "bot", "closed", "all"] as const;
type Filter = (typeof FILTERS)[number];
const SOUND_KEY = "supportpilot:inbox-sound";

const DOT: Record<InboxConversation["status"], string> = {
  waiting_for_human: "bg-amber-500",
  human: "bg-brand-600",
  bot: "bg-emerald-500",
  closed: "bg-slate-300",
};

function beep() {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = 880;
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.35);
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch {
    // audio unavailable
  }
}

export function InboxPage() {
  const t = useTranslations("app.inbox");
  const format = useFormatter();
  // Re-renders every minute so relative times ("vor 2 Min.") stay current.
  const now = useNow({ updateInterval: 60_000 });
  const errorMessage = useErrorMessage();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const selectedId = searchParams.get("c");

  const [filter, setFilter] = useState<Filter>("waiting");
  const [mine, setMine] = useState(false);
  const [items, setItems] = useState<InboxConversation[] | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [waiting, setWaiting] = useState(0);
  const [error, setError] = useState<string | null>(null);
  // Rendered only client-side (after the session has loaded), so storage can be read directly.
  const [sound, setSound] = useState(() => {
    try {
      return localStorage.getItem(SOUND_KEY) === "1";
    } catch {
      return false;
    }
  });
  const selected = useRef(selectedId);

  useEffect(() => {
    selected.current = selectedId;
  }, [selectedId]);

  const loadList = useCallback(
    () =>
      Promise.all([
        api.get<{ items: InboxConversation[] }>(
          `/api/v1/inbox/conversations?status=${filter}&mine=${mine}`,
        ),
        api.get<{ waiting: number }>("/api/v1/inbox/summary"),
      ]).then(
        ([list, summary]) => {
          setItems(list.items);
          setWaiting(summary.waiting);
        },
        (err: unknown) => setError(errorMessage(err)),
      ),
    [filter, mine, errorMessage],
  );

  const loadDetail = useCallback(async () => {
    const id = selected.current;
    if (!id) return;
    try {
      setDetail(await api.get<ConversationDetail>(`/api/v1/inbox/conversations/${id}`));
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [errorMessage]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  // A stale detail is never shown: rendering checks that it matches the selected id.
  useEffect(() => {
    if (selectedId) void loadDetail();
  }, [selectedId, loadDetail]);

  // Unread indicator in the browser tab.
  useEffect(() => {
    const base = t("title");
    document.title = waiting > 0 ? `(${waiting}) ${base}` : base;
  }, [waiting, t]);

  const onEvent = useCallback(
    (event: InboxEvent) => {
      if (event.type === "message" && event.data.conversation_id === selected.current) {
        const message = event.data.message as InboxMessage;
        setDetail((d) =>
          d && !d.messages.some((m) => m.id === message.id)
            ? { ...d, messages: [...d.messages, message] }
            : d,
        );
      }
      if (event.type === "conversation") {
        if (event.data.status === "waiting_for_human" && sound) beep();
        if (event.data.id === selected.current) void loadDetail();
      }
      if (event.type === "ticket" && detail?.ticket?.id === event.data.id) void loadDetail();
      void loadList();
    },
    [loadList, loadDetail, sound, detail?.ticket?.id],
  );
  const connected = useInboxEvents(onEvent);

  function select(id: string | null) {
    router.replace(id ? `${pathname}?c=${id}` : pathname);
  }

  function toggleSound(on: boolean) {
    setSound(on);
    try {
      localStorage.setItem(SOUND_KEY, on ? "1" : "0");
    } catch {
      /* storage unavailable */
    }
  }

  return (
    <>
      <PageHeader
        title={t("title")}
        subtitle={t("subtitle")}
        actions={
          <div className="flex items-center gap-4 text-sm">
            <span
              className={cn(
                "inline-flex items-center gap-1.5",
                connected ? "text-emerald-700" : "text-slate-500",
              )}
              role="status"
            >
              <span
                className={cn("size-2 rounded-full", connected ? "bg-emerald-500" : "bg-slate-400")}
                aria-hidden="true"
              />
              {connected ? t("live") : t("reconnecting")}
            </span>
            <Checkbox
              label={t("sound")}
              checked={sound}
              onChange={(e) => toggleSound(e.target.checked)}
            />
          </div>
        }
      />
      {error && (
        <Alert tone="error" className="mb-4">
          {error}
        </Alert>
      )}
      <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
        <Card className={cn("overflow-hidden", selectedId && "hidden lg:block")}>
          <div className="space-y-3 border-b border-slate-200 p-3">
            <div role="tablist" aria-label={t("title")} className="flex flex-wrap gap-1">
              {FILTERS.map((f) => (
                <button
                  key={f}
                  role="tab"
                  aria-selected={filter === f}
                  onClick={() => setFilter(f)}
                  className={cn(
                    "rounded-full px-3 py-1 text-xs font-medium",
                    filter === f
                      ? "bg-brand-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200",
                  )}
                >
                  {t(`filters.${f}`)}
                  {f === "waiting" && waiting > 0 && ` (${waiting})`}
                </button>
              ))}
            </div>
            <Checkbox
              label={t("mine")}
              checked={mine}
              onChange={(e) => setMine(e.target.checked)}
            />
          </div>
          {items === null ? (
            <SkeletonList rows={4} label={t("loading")} />
          ) : items.length === 0 ? (
            <p className="p-4 text-sm text-slate-500">{t("empty")}</p>
          ) : (
            <ul className="max-h-[70vh] divide-y divide-slate-100 overflow-y-auto">
              {items.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    onClick={() => select(c.id)}
                    aria-current={c.id === selectedId ? "true" : undefined}
                    className={cn(
                      "block w-full px-4 py-3 text-left hover:bg-slate-50",
                      c.id === selectedId && "bg-brand-50",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-2">
                        <span
                          className={cn("size-2 shrink-0 rounded-full", DOT[c.status])}
                          aria-hidden="true"
                        />
                        <span className="truncate text-sm font-medium text-slate-900">
                          {c.ticket
                            ? `#${c.ticket.number} ${c.ticket.subject}`
                            : t(`status.${c.status}`)}
                        </span>
                      </span>
                      <span className="shrink-0 text-xs text-slate-500">
                        {format.relativeTime(new Date(c.last_message_at), now)}
                      </span>
                    </div>
                    {c.preview && (
                      <p className="mt-1 truncate text-xs text-slate-600">{c.preview}</p>
                    )}
                    <p className="mt-1 text-[11px] text-slate-500">
                      {t(`status.${c.status}`)}
                      {c.assignee_name && ` · ${c.assignee_name}`}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className={cn(!selectedId && "hidden lg:block")}>
          {detail && detail.conversation.id === selectedId ? (
            <ConversationView
              detail={detail}
              onReload={async () => {
                await loadDetail();
                await loadList();
              }}
              onBack={() => select(null)}
            />
          ) : selectedId ? (
            <Card className="p-6">
              <SkeletonList rows={3} label={t("loading")} />
            </Card>
          ) : (
            <Card className="p-10 text-center text-sm text-slate-500">{t("select")}</Card>
          )}
        </div>
      </div>
    </>
  );
}
