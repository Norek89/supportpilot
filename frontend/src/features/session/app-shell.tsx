"use client";

import { Suspense, useState, type ReactNode } from "react";
import { useTranslations } from "next-intl";

import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { Link, usePathname } from "@/i18n/navigation";
import { cn } from "@/lib/cn";

import { BillingBanner } from "@/features/billing/billing-banner";

import { useSession } from "./session-provider";

type NavItem = {
  href:
    | "/dashboard"
    | "/inbox"
    | "/tickets"
    | "/knowledge"
    | "/widget"
    | "/team"
    | "/company"
    | "/billing"
    | "/account"
    | null;
  label: string;
  adminOnly?: boolean;
  soon?: boolean;
};

export function AppShell({ children }: { children: ReactNode }) {
  const t = useTranslations("app");
  const { me, logout } = useSession();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  const items: NavItem[] = [
    { href: "/dashboard", label: t("nav.overview") },
    { href: "/inbox", label: t("nav.inbox") },
    { href: "/tickets", label: t("nav.tickets") },
    { href: "/knowledge", label: t("nav.knowledge") },
    { href: "/widget", label: t("nav.widget"), adminOnly: true },
    { href: "/team", label: t("nav.team"), adminOnly: true },
    { href: "/company", label: t("nav.company"), adminOnly: true },
    { href: "/billing", label: t("nav.billing"), adminOnly: true },
    { href: "/account", label: t("nav.account") },
  ];
  const visible = items.filter((item) => !item.adminOnly || me.role === "company_admin");

  const nav = (
    <nav aria-label={t("nav.mainNavigation")} className="flex flex-1 flex-col gap-1">
      {visible.map((item) =>
        item.href ? (
          <Link
            key={item.label}
            href={item.href}
            onClick={() => setOpen(false)}
            aria-current={pathname === item.href ? "page" : undefined}
            className={cn(
              "rounded-lg px-3 py-2 text-sm font-medium",
              pathname === item.href
                ? "bg-brand-50 text-brand-700"
                : "text-slate-700 hover:bg-slate-100",
            )}
          >
            {item.label}
          </Link>
        ) : (
          <span
            key={item.label}
            aria-disabled="true"
            className="flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm text-slate-400"
          >
            <span className="truncate">{item.label}</span>
            <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
              {t("nav.comingSoon")}
            </span>
          </span>
        ),
      )}
    </nav>
  );

  const footer = (
    <div className="space-y-3 border-t border-slate-200 pt-4">
      <div className="text-sm">
        <p className="truncate font-medium text-slate-900">{me.full_name ?? me.email}</p>
        <p className="truncate text-slate-500">
          {me.company.name} · {t(`roles.${me.role}`)}
        </p>
      </div>
      <div className="flex items-center justify-between">
        <Suspense>
          <LocaleSwitcher />
        </Suspense>
        <button
          type="button"
          onClick={() => void logout()}
          className="text-sm font-medium text-slate-700 hover:text-slate-900"
        >
          {t("nav.logout")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:flex">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col gap-6 border-r border-slate-200 bg-white p-4 lg:flex">
        <Logo className="px-2 pt-1" />
        {nav}
        {footer}
      </aside>

      {/* Mobile top bar + drawer */}
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
        <Logo />
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="rounded-md p-2 text-slate-700 hover:bg-slate-100"
          aria-label={t("nav.openMenu")}
          aria-expanded={open}
        >
          <svg
            viewBox="0 0 24 24"
            className="size-6"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <path d="M4 6h16M4 12h16M4 18h16" strokeLinecap="round" />
          </svg>
        </button>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <button
            type="button"
            className="absolute inset-0 bg-slate-900/40"
            aria-label={t("nav.closeMenu")}
            onClick={() => setOpen(false)}
          />
          <div className="absolute inset-y-0 left-0 flex w-72 flex-col gap-6 bg-white p-4 shadow-xl">
            <Logo className="px-2 pt-1" />
            {nav}
            {footer}
          </div>
        </div>
      )}

      <main className="flex-1 px-4 py-6 sm:px-8 sm:py-10">
        <div className="mx-auto max-w-5xl">
          <BillingBanner />
          {children}
        </div>
      </main>
    </div>
  );
}
