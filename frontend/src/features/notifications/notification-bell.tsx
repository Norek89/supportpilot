"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, FileWarning, Inbox, UserCheck, type LucideIcon } from "lucide-react";
import { useFormatter, useNow, useTranslations } from "next-intl";

import { usePathname, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/cn";

interface Item {
  id: string;
  kind: "handover" | "assigned" | "document_failed";
  title: string;
  number: number | null;
  at: string;
  conversation_id: string | null;
  unread: boolean;
}
interface Notifications {
  items: Item[];
  unread: number;
}

const ICONS: Record<Item["kind"], LucideIcon> = {
  handover: Inbox,
  assigned: UserCheck,
  document_failed: FileWarning,
};
const POLL_MS = 30_000;

/** Bell with unread count and a dropdown of recent notifications. */
export function NotificationBell() {
  const t = useTranslations("app.notifications");
  const format = useFormatter();
  const now = useNow({ updateInterval: 60_000 });
  const router = useRouter();
  const pathname = usePathname();
  const [data, setData] = useState<Notifications | null>(null);
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLDivElement>(null);

  const load = useCallback(
    () => api.get<Notifications>("/api/v1/notifications").then(setData, () => undefined),
    [],
  );

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load, pathname]);

  // Close on outside click and Escape.
  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (panel.current && !panel.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function markAllRead() {
    const updated = await api.post<Notifications>("/api/v1/notifications/seen").catch(() => null);
    if (updated) setData(updated);
  }

  function openItem(item: Item) {
    setOpen(false);
    router.push(item.conversation_id ? `/inbox?c=${item.conversation_id}` : "/knowledge");
  }

  const unread = data?.unread ?? 0;

  return (
    <div ref={panel} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={unread ? t("labelUnread", { count: unread }) : t("label")}
        className="relative flex size-9 items-center justify-center rounded-lg text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100 hover:text-slate-900"
      >
        <Bell aria-hidden="true" className="size-[18px]" />
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="absolute -top-1 -right-1 flex min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] leading-4 font-semibold text-white ring-2 ring-surface"
          >
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label={t("title")}
          className="absolute right-0 z-40 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-2xl bg-surface shadow-xl ring-1 ring-slate-200"
        >
          <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
            <p className="text-sm font-semibold text-slate-900">{t("title")}</p>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => void markAllRead()}
                className="text-xs font-medium text-brand-700 hover:underline"
              >
                {t("markAll")}
              </button>
            )}
          </div>
          {!data || data.items.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-slate-500">{t("empty")}</p>
          ) : (
            <ul className="max-h-96 overflow-y-auto py-1">
              {data.items.map((item) => {
                const Icon = ICONS[item.kind];
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => openItem(item)}
                      className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-slate-50"
                    >
                      <span
                        className={cn(
                          "mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg",
                          item.kind === "document_failed"
                            ? "bg-red-50 text-red-700"
                            : "bg-brand-50 text-brand-700",
                        )}
                      >
                        <Icon aria-hidden="true" className="size-4" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm text-slate-900">
                          {t(`kinds.${item.kind}`, {
                            number: item.number ?? 0,
                            title: item.title,
                          })}
                        </span>
                        <span className="block text-xs text-slate-500">
                          {format.relativeTime(new Date(item.at), now)}
                        </span>
                      </span>
                      {item.unread && (
                        <span className="mt-2 size-2 shrink-0 rounded-full bg-brand-600">
                          <span className="sr-only">{t("unread")}</span>
                        </span>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
