"use client";

import { useCallback, useEffect, useState } from "react";
import { LogOut } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SelectField, TextField } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { CompanyDetail, CompanyUsage, PlatformAdmin, PlatformOverview } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

type StatusFilter = "" | "active" | "deactivated";
type Action = "activate" | "deactivate" | "schedule-deletion";

const AUDIT_LABELS: Record<
  string,
  "auditDeactivated" | "auditActivated" | "auditDeletionScheduled" | "auditDeletionCancelled"
> = {
  "platform.company_deactivated": "auditDeactivated",
  "platform.company_activated": "auditActivated",
  "platform.company_deletion_scheduled": "auditDeletionScheduled",
  "platform.company_deletion_cancelled": "auditDeletionCancelled",
};

function bytes(value: number, format: ReturnType<typeof useFormatter>): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${format.number(size, { maximumFractionDigits: unit === 0 ? 0 : 1 })} ${units[unit]}`;
}

export function PlatformHome() {
  const t = useTranslations("platform.home");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const router = useRouter();
  const [admin, setAdmin] = useState<PlatformAdmin | null>(null);
  const [overview, setOverview] = useState<PlatformOverview | null>(null);
  const [companies, setCompanies] = useState<{ items: CompanyUsage[]; total: number } | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("");
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<PlatformAdmin>("/api/v1/platform/auth/me", "platform")
      .then(setAdmin)
      .catch(() => router.replace("/platform/login"));
  }, [router]);

  const load = useCallback(() => {
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (status) params.set("status", status);
    return Promise.all([
      api.get<PlatformOverview>("/api/v1/platform/overview", "platform"),
      api.get<{ items: CompanyUsage[]; total: number }>(
        `/api/v1/platform/companies?${params.toString()}`,
        "platform",
      ),
    ]).then(
      ([o, c]) => {
        setOverview(o);
        setCompanies(c);
        setError(null);
      },
      (err: unknown) => setError(errorMessage(err)),
    );
  }, [query, status, errorMessage]);

  useEffect(() => {
    if (!admin) return;
    // Debounce typing in the search field.
    const timer = window.setTimeout(() => void load(), 250);
    return () => window.clearTimeout(timer);
  }, [admin, load]);

  async function logout() {
    await api.post("/api/v1/platform/auth/logout", undefined, "platform").catch(() => undefined);
    router.replace("/platform/login");
  }

  if (!admin) {
    return (
      <div className="flex min-h-screen items-center justify-center" role="status">
        <Spinner className="size-6 text-brand-600" />
      </div>
    );
  }

  const date = (iso: string | null) =>
    iso ? format.dateTime(new Date(iso), { dateStyle: "medium" }) : "–";

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-slate-200 bg-surface/90 px-4 py-3 backdrop-blur sm:px-6">
        <div className="flex items-center gap-3">
          <Logo />
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
            {t("badge")}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Button variant="ghost" onClick={() => void logout()}>
            <LogOut aria-hidden="true" />
            {t("logout")}
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-6 px-4 py-10 sm:px-6">
        <PageHeader title={t("title")} subtitle={t("signedInAs", { email: admin.email })} />
        {error && <Alert tone="error">{error}</Alert>}

        {overview && (
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-6">
            {[
              [t("tiles.companies"), `${overview.active_companies} / ${overview.companies}`],
              [t("tiles.conversations"), format.number(overview.conversations_30d)],
              [t("tiles.botAnswers"), format.number(overview.bot_answers_30d)],
              [t("tiles.tokens"), format.number(overview.tokens_30d)],
              [t("tiles.storage"), bytes(overview.storage_bytes, format)],
              [
                t("tiles.mrr"),
                format.number(overview.mrr_cents / 100, { style: "currency", currency: "EUR" }),
              ],
            ].map(([label, value]) => (
              <Card key={label} className="p-4">
                <p className="text-xs font-medium text-slate-500">{label}</p>
                <p className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">{value}</p>
              </Card>
            ))}
          </div>
        )}
        <p className="text-xs text-slate-500">{t("privacyNote")}</p>

        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-end gap-4 border-b border-slate-200 p-4">
            <div className="min-w-60 flex-1">
              <TextField
                label={t("search")}
                type="search"
                value={query}
                maxLength={100}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <SelectField
              label={t("status")}
              value={status}
              onChange={(e) => setStatus(e.target.value as StatusFilter)}
              options={[
                { value: "", label: t("statusAll") },
                { value: "active", label: t("statusActive") },
                { value: "deactivated", label: t("statusDeactivated") },
              ]}
            />
          </div>
          {companies === null ? (
            <div className="flex justify-center p-8">
              <Spinner className="size-5 text-brand-600" />
            </div>
          ) : companies.items.length === 0 ? (
            <p className="p-4 text-sm text-slate-500">{t("empty")}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">{t("columns.company")}</th>
                    <th className="px-4 py-2 font-medium">{t("columns.status")}</th>
                    <th className="px-4 py-2 font-medium">{t("columns.plan")}</th>
                    <th className="px-4 py-2 text-right font-medium">{t("columns.users")}</th>
                    <th className="px-4 py-2 text-right font-medium">
                      {t("columns.conversations")}
                    </th>
                    <th className="px-4 py-2 text-right font-medium">{t("columns.tokens")}</th>
                    <th className="px-4 py-2 text-right font-medium">{t("columns.documents")}</th>
                    <th className="px-4 py-2 font-medium">{t("columns.lastActivity")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {companies.items.map((c) => (
                    <tr
                      key={c.id}
                      className={cn("hover:bg-slate-50", c.id === selected && "bg-brand-50")}
                    >
                      <td className="px-4 py-2">
                        <button
                          type="button"
                          className="text-left font-medium text-brand-700 hover:underline"
                          onClick={() => setSelected(c.id === selected ? null : c.id)}
                          aria-expanded={c.id === selected}
                        >
                          {c.name}
                        </button>
                        <p className="text-xs text-slate-500">{c.slug}</p>
                      </td>
                      <td className="px-4 py-2">
                        <StatusBadge status={c.status} />
                      </td>
                      <td className="px-4 py-2 text-slate-700">
                        {c.plan ? t(`plans.${c.plan}`) : "–"}
                        {c.subscription_status && (
                          <span className="block text-xs text-slate-500">
                            {t(`subscription.${c.subscription_status}`)}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2 text-right tabular-nums">{c.active_users}</td>
                      <td className="px-4 py-2 text-right tabular-nums">{c.conversations_30d}</td>
                      <td className="px-4 py-2 text-right tabular-nums">
                        {format.number(c.tokens_30d)}
                      </td>
                      <td className="px-4 py-2 text-right tabular-nums">
                        {c.documents} · {bytes(c.storage_bytes, format)}
                      </td>
                      <td className="px-4 py-2 text-slate-600">{date(c.last_activity_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {companies.total > companies.items.length && (
                <p className="p-4 text-xs text-slate-500">
                  {t("truncated", { shown: companies.items.length, total: companies.total })}
                </p>
              )}
            </div>
          )}
        </Card>

        {selected && (
          <CompanyPanel
            key={selected}
            companyId={selected}
            onClose={() => setSelected(null)}
            onChanged={load}
          />
        )}
      </main>
    </div>
  );
}

function StatusBadge({ status }: { status: CompanyUsage["status"] }) {
  const t = useTranslations("platform.home");
  return (
    <span
      className={cn(
        "rounded-full px-2.5 py-0.5 text-xs font-medium",
        status === "active" ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700",
      )}
    >
      {status === "active" ? t("statusActive") : t("statusDeactivated")}
    </span>
  );
}

function CompanyPanel({
  companyId,
  onClose,
  onChanged,
}: {
  companyId: string;
  onClose: () => void;
  onChanged: () => Promise<void>;
}) {
  const t = useTranslations("platform.home");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const [detail, setDetail] = useState<CompanyDetail | null>(null);
  const [confirming, setConfirming] = useState<Exclude<Action, "activate"> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    () =>
      api
        .get<CompanyDetail>(`/api/v1/platform/companies/${companyId}`, "platform")
        .then(setDetail, (err: unknown) => setError(errorMessage(err))),
    [companyId, errorMessage],
  );

  useEffect(() => {
    void load();
  }, [load]);

  async function run(action: Action) {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/api/v1/platform/companies/${companyId}/${action}`, undefined, "platform");
      setConfirming(null);
      await Promise.all([load(), onChanged()]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!detail) {
    return error ? <Alert tone="error">{error}</Alert> : null;
  }
  const { company } = detail;
  const active = company.status === "active";
  const date = (iso: string | null) =>
    iso ? format.dateTime(new Date(iso), { dateStyle: "medium" }) : "–";

  return (
    <Card className="p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{company.name}</h2>
          <p className="text-sm text-slate-500">
            {t("since", { date: date(company.created_at) })}
            {company.deactivated_at &&
              ` · ${t("deactivatedOn", { date: date(company.deactivated_at) })}`}
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={onClose}>
          {t("close")}
        </Button>
      </div>
      {error && (
        <Alert tone="error" className="mt-4">
          {error}
        </Alert>
      )}

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <section>
          <h3 className="text-sm font-semibold text-slate-900">{t("admins")}</h3>
          <ul className="mt-2 space-y-1 text-sm text-slate-700">
            {detail.admins.map((a) => (
              <li key={a.email}>
                {a.name ? `${a.name} · ` : ""}
                <a href={`mailto:${a.email}`} className="text-brand-700 hover:underline">
                  {a.email}
                </a>
                <span className="text-xs text-slate-500">
                  {" "}
                  · {t("lastLogin", { date: date(a.last_login_at) })}
                </span>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h3 className="text-sm font-semibold text-slate-900">{t("history")}</h3>
          {detail.audit.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">{t("historyEmpty")}</p>
          ) : (
            <ul className="mt-2 space-y-1 text-sm text-slate-700">
              {detail.audit.map((e) => (
                <li key={`${e.action}-${e.created_at}`}>
                  {date(e.created_at)} ·{" "}
                  {AUDIT_LABELS[e.action] ? t(AUDIT_LABELS[e.action]) : e.action}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="mt-6 border-t border-slate-100 pt-4">
        {company.deletion_scheduled_for && (
          <Alert tone="error" className="mb-4">
            {t("deletionScheduled", { date: date(company.deletion_scheduled_for) })}
          </Alert>
        )}
        {confirming ? (
          <div className="space-y-3">
            <Alert tone="error">
              {confirming === "deactivate"
                ? t("deactivateWarning", { name: company.name })
                : t("deleteWarning", { name: company.name })}
            </Alert>
            <div className="flex gap-2">
              <Button variant="danger" loading={busy} onClick={() => void run(confirming)}>
                {confirming === "deactivate" ? t("deactivateConfirm") : t("deleteConfirm")}
              </Button>
              <Button variant="ghost" onClick={() => setConfirming(null)}>
                {t("cancel")}
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {active ? (
              <Button variant="danger" onClick={() => setConfirming("deactivate")}>
                {t("deactivate")}
              </Button>
            ) : (
              <Button loading={busy} onClick={() => void run("activate")}>
                {company.deletion_scheduled_for ? t("cancelDeletion") : t("activate")}
              </Button>
            )}
            {!company.deletion_scheduled_for && (
              <Button variant="danger" onClick={() => setConfirming("schedule-deletion")}>
                {t("delete")}
              </Button>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
