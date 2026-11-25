"use client";

import { Suspense, useEffect, useState, type ReactNode } from "react";
import {
  BookOpen,
  Building2,
  CreditCard,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Search,
  Ticket,
  UserCircle,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useTranslations } from "next-intl";

import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { BillingBanner } from "@/features/billing/billing-banner";
import { NotificationBell } from "@/features/notifications/notification-bell";
import { CommandPalette } from "@/features/search/command-palette";
import { Link, usePathname } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/cn";

import { useSession } from "./session-provider";

type Href =
  | "/dashboard"
  | "/inbox"
  | "/tickets"
  | "/knowledge"
  | "/widget"
  | "/team"
  | "/company"
  | "/billing"
  | "/account";

interface NavItem {
  href: Href;
  label: string;
  Icon: LucideIcon;
  adminOnly?: boolean;
  badge?: number;
}

const WAITING_POLL_MS = 30_000;

function initials(name: string): string {
  const parts = name
    .replace(/@.*/, "")
    .split(/[\s._-]+/)
    .filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "?";
}

/** Number of conversations waiting for a human (badge on "Inbox"). */
function useWaitingCount(pathname: string): number {
  const [waiting, setWaiting] = useState(0);
  useEffect(() => {
    let active = true;
    const load = () =>
      api.get<{ waiting: number }>("/api/v1/inbox/summary").then(
        (data) => {
          if (active) setWaiting(data.waiting);
        },
        () => undefined,
      );
    void load();
    const timer = window.setInterval(() => void load(), WAITING_POLL_MS);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [pathname]);
  return waiting;
}

export function AppShell({ children }: { children: ReactNode }) {
  const t = useTranslations("app");
  const { me, logout } = useSession();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const waiting = useWaitingCount(pathname);
  const [searchOpen, setSearchOpen] = useState(false);

  // Ctrl+K / Cmd+K opens the search from anywhere.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
  const isAdmin = me.role === "company_admin";
  const displayName = me.full_name ?? me.email;

  const groups: { label: string; items: NavItem[] }[] = [
    {
      label: t("nav.groupWork"),
      items: [
        { href: "/dashboard", label: t("nav.overview"), Icon: LayoutDashboard },
        { href: "/inbox", label: t("nav.inbox"), Icon: Inbox, badge: waiting },
        { href: "/tickets", label: t("nav.tickets"), Icon: Ticket },
      ],
    },
    {
      label: t("nav.groupKnowledge"),
      items: [
        { href: "/knowledge", label: t("nav.knowledge"), Icon: BookOpen },
        { href: "/widget", label: t("nav.widget"), Icon: MessageSquare, adminOnly: true },
      ],
    },
    {
      label: t("nav.groupAdmin"),
      items: [
        { href: "/team", label: t("nav.team"), Icon: Users, adminOnly: true },
        { href: "/company", label: t("nav.company"), Icon: Building2, adminOnly: true },
        { href: "/billing", label: t("nav.billing"), Icon: CreditCard, adminOnly: true },
        { href: "/account", label: t("nav.account"), Icon: UserCircle },
      ],
    },
  ];

  const nav = (
    <nav
      aria-label={t("nav.mainNavigation")}
      className="flex flex-1 flex-col gap-5 overflow-y-auto"
    >
      {groups.map((group) => {
        const items = group.items.filter((item) => !item.adminOnly || isAdmin);
        if (items.length === 0) return null;
        return (
          <div key={group.label}>
            <p className="mb-1 px-3 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
              {group.label}
            </p>
            <ul className="space-y-0.5">
              {items.map(({ href, label, Icon, badge }) => {
                const current = pathname === href;
                return (
                  <li key={href}>
                    <Link
                      href={href}
                      onClick={() => setOpen(false)}
                      aria-current={current ? "page" : undefined}
                      className={cn(
                        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                        current
                          ? "bg-brand-50 text-brand-700"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                      )}
                    >
                      <Icon aria-hidden="true" className="size-[18px] shrink-0" />
                      <span className="flex-1 truncate">{label}</span>
                      {badge ? (
                        <span className="rounded-full bg-brand-600 px-1.5 py-px text-[11px] font-semibold text-white tabular-nums">
                          {badge}
                          <span className="sr-only"> {t("nav.waiting")}</span>
                        </span>
                      ) : null}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </nav>
  );

  const footer = (
    <div className="space-y-3 border-t border-slate-200 pt-4">
      <div className="flex items-center gap-3 px-1">
        <span
          aria-hidden="true"
          className="flex size-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-accent-500 text-xs font-semibold text-white"
        >
          {initials(displayName)}
        </span>
        <div className="min-w-0 flex-1 text-sm">
          <p className="truncate font-medium text-slate-900">{displayName}</p>
          <p className="truncate text-xs text-slate-500">
            {me.company.name} · {t(`roles.${me.role}`)}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void logout()}
          aria-label={t("nav.logout")}
          title={t("nav.logout")}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
        >
          <LogOut aria-hidden="true" className="size-[18px]" />
        </button>
      </div>
      <div className="flex items-center justify-between gap-2 px-1">
        <ThemeToggle />
        <Suspense>
          <LocaleSwitcher />
        </Suspense>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:flex">
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col gap-6 border-r border-slate-200 bg-surface p-4 lg:flex">
        <Logo className="px-2 pt-1" />
        {nav}
        {footer}
      </aside>

      {/* Mobile top bar + drawer */}
      <div className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-surface/90 px-4 py-3 backdrop-blur lg:hidden">
        <Logo />
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSearchOpen(true)}
            aria-label={t("search.title")}
            className="rounded-lg p-2 text-slate-700 hover:bg-slate-100"
          >
            <Search aria-hidden="true" className="size-5" />
          </button>
          <NotificationBell />
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="relative rounded-lg p-2 text-slate-700 hover:bg-slate-100"
            aria-label={t("nav.openMenu")}
            aria-expanded={open}
          >
            <Menu aria-hidden="true" className="size-6" />
            {waiting > 0 && (
              <span
                aria-hidden="true"
                className="absolute top-1.5 right-1.5 size-2 rounded-full bg-brand-600"
              />
            )}
          </button>
        </div>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <button
            type="button"
            className="absolute inset-0 bg-black/40"
            aria-label={t("nav.closeMenu")}
            onClick={() => setOpen(false)}
          />
          <div className="absolute inset-y-0 left-0 flex w-72 flex-col gap-6 bg-surface p-4 shadow-xl">
            <div className="flex items-center justify-between">
              <Logo className="px-2 pt-1" />
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label={t("nav.closeMenu")}
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              >
                <X aria-hidden="true" className="size-5" />
              </button>
            </div>
            {nav}
            {footer}
          </div>
        </div>
      )}

      <main className="min-w-0 flex-1 px-4 py-6 sm:px-8 sm:py-8">
        <div className="mx-auto max-w-6xl">
          {/* Desktop top bar: search and notifications */}
          <div className="mb-6 hidden items-center justify-between gap-4 lg:flex">
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              className="flex w-full max-w-sm items-center gap-2 rounded-lg bg-surface px-3 py-2 text-sm text-slate-500 ring-1 ring-slate-200 hover:ring-slate-300"
            >
              <Search aria-hidden="true" className="size-4" />
              <span className="flex-1 text-left">{t("search.placeholder")}</span>
              <kbd className="rounded border border-slate-200 px-1.5 text-[11px] text-slate-500">
                {t("search.shortcut")}
              </kbd>
            </button>
            <NotificationBell />
          </div>
          <CommandPalette open={searchOpen} onClose={() => setSearchOpen(false)} />
          <BillingBanner />
          {children}
        </div>
      </main>
    </div>
  );
}
