"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { BookOpen, FileText, MessageSquare, Search, Ticket, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";

import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/cn";

interface Hit {
  id: string;
  title: string;
  snippet: string | null;
  conversation_id: string | null;
}
type Group = "conversations" | "tickets" | "documents" | "faq";
type Results = Record<Group, Hit[]>;

const GROUPS: { key: Group; Icon: LucideIcon }[] = [
  { key: "conversations", Icon: MessageSquare },
  { key: "tickets", Icon: Ticket },
  { key: "faq", Icon: BookOpen },
  { key: "documents", Icon: FileText },
];
const DEBOUNCE_MS = 200;
const MIN_LENGTH = 2;

function target(group: Group, hit: Hit): string {
  if ((group === "conversations" || group === "tickets") && hit.conversation_id) {
    return `/inbox?c=${hit.conversation_id}`;
  }
  return "/knowledge";
}

/** Search across conversations, tickets and knowledge. Opens with Ctrl+K / Cmd+K. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useTranslations("app.search");
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Results | null>(null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (open && !element.open) element.showModal();
    if (!open && element.open) element.close();
  }, [open]);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < MIN_LENGTH) return;
    const timer = window.setTimeout(() => {
      setLoading(true);
      api
        .get<Results>(`/api/v1/search?q=${encodeURIComponent(trimmed)}`)
        .then(
          (data) => {
            setResults(data);
            setActive(0);
          },
          () => setResults(null),
        )
        .finally(() => setLoading(false));
    }, DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [query]);

  const flat = useMemo(
    () =>
      query.trim().length < MIN_LENGTH || !results
        ? []
        : GROUPS.flatMap(({ key }) => results[key].map((hit) => ({ group: key, hit }))),
    [results, query],
  );

  function go(index: number) {
    const item = flat[index];
    if (!item) return;
    onClose();
    setQuery("");
    setResults(null);
    router.push(target(item.group, item.hit));
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, flat.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(active);
    }
  }

  const short = query.trim().length < MIN_LENGTH;
  const positioned = flat.map((entry, position) => ({ ...entry, position }));

  return (
    <dialog
      ref={dialog}
      aria-label={t("title")}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === dialog.current) onClose(); // click on the backdrop
      }}
      className="mx-auto mt-[12vh] mb-auto w-[calc(100%-2rem)] max-w-xl overflow-hidden rounded-2xl bg-surface p-0 text-slate-900 shadow-2xl ring-1 ring-slate-200 backdrop:bg-black/40 backdrop:backdrop-blur-[2px]"
    >
      <div className="flex items-center gap-3 border-b border-slate-200 px-4">
        <Search aria-hidden="true" className="size-5 shrink-0 text-slate-400" />
        <input
          autoFocus
          type="search"
          role="combobox"
          aria-expanded={flat.length > 0}
          aria-controls={listId}
          aria-activedescendant={flat.length ? `${listId}-${active}` : undefined}
          aria-label={t("title")}
          placeholder={t("placeholder")}
          value={query}
          maxLength={100}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          className="h-14 w-full bg-transparent text-base text-slate-900 outline-none placeholder:text-slate-400"
        />
        <kbd className="hidden rounded border border-slate-200 px-1.5 text-xs text-slate-500 sm:block">
          Esc
        </kbd>
      </div>

      <div className="max-h-[60vh] overflow-y-auto p-2">
        {short ? (
          <p className="px-3 py-6 text-center text-sm text-slate-500">{t("hint")}</p>
        ) : loading && !results ? (
          <p role="status" className="px-3 py-6 text-center text-sm text-slate-500">
            {t("searching")}
          </p>
        ) : flat.length === 0 ? (
          <p role="status" className="px-3 py-6 text-center text-sm text-slate-500">
            {t("empty")}
          </p>
        ) : (
          <ul id={listId} role="listbox" aria-label={t("title")}>
            {GROUPS.map(({ key, Icon }) => {
              const entries = positioned.filter((entry) => entry.group === key);
              if (entries.length === 0) return null;
              return (
                <li key={key} role="presentation">
                  <p className="px-3 pt-3 pb-1 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
                    {t(`groups.${key}`)}
                  </p>
                  <ul role="presentation">
                    {entries.map(({ hit, position }) => (
                      <li
                        key={`${key}-${hit.id}`}
                        id={`${listId}-${position}`}
                        role="option"
                        aria-selected={active === position}
                        onMouseEnter={() => setActive(position)}
                        onClick={() => go(position)}
                        className={cn(
                          "flex cursor-pointer items-start gap-3 rounded-lg px-3 py-2",
                          active === position ? "bg-brand-50" : "hover:bg-slate-50",
                        )}
                      >
                        <Icon
                          aria-hidden="true"
                          className="mt-0.5 size-4 shrink-0 text-slate-500"
                        />
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-medium text-slate-900">
                            {hit.title}
                          </span>
                          {hit.snippet && (
                            <span className="block truncate text-xs text-slate-500">
                              {hit.snippet}
                            </span>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </dialog>
  );
}
