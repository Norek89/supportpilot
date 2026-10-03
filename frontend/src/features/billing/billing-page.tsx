"use client";

import { useCallback, useEffect, useState } from "react";
import { useFormatter, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { api } from "@/lib/api/client";
import type { BillingStatus, PlanId } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

const STATUS_STYLE: Record<string, string> = {
  trialing: "bg-brand-50 text-brand-700",
  active: "bg-emerald-50 text-emerald-700",
  past_due: "bg-amber-50 text-amber-800",
  canceled: "bg-red-50 text-red-700",
  inactive: "bg-red-50 text-red-700",
};

function UsageBar({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  const t = useTranslations("app.billing");
  const share = limit ? Math.min(used / limit, 1) : 0;
  return (
    <div>
      <div className="flex justify-between gap-2 text-sm">
        <span className="text-slate-700">{label}</span>
        <span className="font-medium text-slate-900 tabular-nums">
          {limit === null ? t("usageUnlimited", { used }) : t("usageOf", { used, limit })}
        </span>
      </div>
      {limit !== null && (
        <div
          className="mt-1 h-1.5 rounded-full bg-slate-100"
          role="meter"
          aria-label={label}
          aria-valuemin={0}
          aria-valuemax={limit}
          aria-valuenow={used}
        >
          <div
            className={cn("h-1.5 rounded-full", share >= 1 ? "bg-red-500" : "bg-brand-600")}
            style={{ width: `${share * 100}%` }}
          />
        </div>
      )}
    </div>
  );
}

export function BillingPage() {
  const t = useTranslations("app.billing");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const isAdmin = me.role === "company_admin";
  const searchParams = useSearchParams();
  const checkout = searchParams.get("checkout");

  const [billing, setBilling] = useState<BillingStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(
    () =>
      api.get<BillingStatus>("/api/v1/billing").then(setBilling, (err: unknown) => {
        setError(errorMessage(err));
      }),
    [errorMessage],
  );

  useEffect(() => {
    void load();
  }, [load]);

  // After returning from Stripe the webhook may take a few seconds: refresh a few times.
  useEffect(() => {
    if (checkout !== "success") return;
    let count = 0;
    const timer = window.setInterval(() => {
      count += 1;
      void load();
      if (count >= 10) window.clearInterval(timer);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [checkout, load]);

  async function redirect(path: string, body?: unknown, key = path) {
    setBusy(key);
    setError(null);
    try {
      const { url } = await api.post<{ url: string }>(path, body);
      window.location.assign(url);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  }

  const money = (cents: number) =>
    format.number(cents / 100, { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
  const date = (iso: string) => format.dateTime(new Date(iso), { dateStyle: "long" });

  if (!billing) {
    return (
      <>
        <PageHeader title={t("title")} />
        {error ? (
          <Alert tone="error">{error}</Alert>
        ) : (
          <div className="flex justify-center p-10" role="status">
            <Spinner className="size-6 text-brand-600" />
          </div>
        )}
      </>
    );
  }

  if (!billing.enabled) {
    return (
      <>
        <PageHeader title={t("title")} />
        <Alert tone="info">{t("disabled")}</Alert>
      </>
    );
  }

  const statusKey = billing.active ? (billing.status ?? "active") : "inactive";
  const subscribed =
    billing.has_billing_account && (billing.status === "active" || billing.status === "past_due");

  let statusText: string;
  if (!billing.active) statusText = t(`reasons.${billing.reason ?? "canceled"}`);
  else if (billing.status === "trialing" && billing.trial_ends_at)
    statusText = t("trialUntil", { date: date(billing.trial_ends_at) });
  else if (billing.cancel_at_period_end && billing.current_period_end)
    statusText = t("endsOn", { date: date(billing.current_period_end) });
  else if (billing.status === "past_due") statusText = t("pastDue");
  else if (billing.current_period_end)
    statusText = t("renewsOn", { date: date(billing.current_period_end) });
  else statusText = "";

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("subtitle")} />
      {checkout === "success" && (
        <Alert tone="success" className="mb-6">
          {t("checkoutSuccess")}
        </Alert>
      )}
      {checkout === "cancel" && (
        <Alert tone="info" className="mb-6">
          {t("checkoutCancel")}
        </Alert>
      )}
      {error && (
        <Alert tone="error" className="mb-6">
          {error}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-base font-semibold text-slate-900">{t(`plans.${billing.plan}`)}</h2>
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-xs font-medium",
                STATUS_STYLE[statusKey],
              )}
            >
              {t(`status.${statusKey}`)}
            </span>
          </div>
          {statusText && <p className="mt-2 text-sm text-slate-700">{statusText}</p>}
          {isAdmin && billing.has_billing_account && (
            <Button
              className="mt-4"
              variant="secondary"
              loading={busy === "portal"}
              onClick={() => void redirect("/api/v1/billing/portal", undefined, "portal")}
            >
              {t("portal")}
            </Button>
          )}
        </Card>

        <Card className="space-y-4 p-6">
          <h2 className="text-base font-semibold text-slate-900">{t("usageTitle")}</h2>
          <UsageBar
            label={t("usageConversations")}
            used={billing.usage.conversations_this_month}
            limit={billing.limits.conversations_per_month}
          />
          <UsageBar
            label={t("usageDocuments")}
            used={billing.usage.documents}
            limit={billing.limits.documents}
          />
          <UsageBar
            label={t("usageUsers")}
            used={billing.usage.users}
            limit={billing.limits.users}
          />
          <p className="text-xs text-slate-500">{t("usageHint")}</p>
        </Card>
      </div>

      <h2 className="mt-10 mb-4 text-lg font-semibold text-slate-900">{t("choosePlan")}</h2>
      <div className="grid gap-4 md:grid-cols-3">
        {billing.plans.map((plan) => {
          const current = subscribed && billing.plan === plan.id;
          return (
            <Card
              key={plan.id}
              className={cn("flex flex-col p-6", current && "ring-2 ring-brand-600")}
            >
              <h3 className="text-base font-semibold text-slate-900">{t(`plans.${plan.id}`)}</h3>
              <p className="mt-2">
                <span className="text-2xl font-semibold text-slate-900">
                  {money(plan.monthly_price_cents)}
                </span>{" "}
                <span className="text-sm text-slate-500">{t("perMonth")}</span>
              </p>
              <ul className="mt-4 flex-1 space-y-1 text-sm text-slate-700">
                <li>
                  {t("limitConversations", { count: plan.limits.conversations_per_month ?? 0 })}
                </li>
                <li>{t("limitDocuments", { count: plan.limits.documents ?? 0 })}</li>
                <li>{t("limitUsers", { count: plan.limits.users ?? 0 })}</li>
              </ul>
              {isAdmin &&
                (current ? (
                  <p className="mt-6 text-sm font-medium text-brand-700">{t("currentPlan")}</p>
                ) : subscribed ? (
                  <Button
                    className="mt-6"
                    variant="secondary"
                    loading={busy === "portal"}
                    onClick={() => void redirect("/api/v1/billing/portal", undefined, "portal")}
                  >
                    {t("changeInPortal")}
                  </Button>
                ) : (
                  <Button
                    className="mt-6"
                    loading={busy === plan.id}
                    onClick={() =>
                      void redirect(
                        "/api/v1/billing/checkout",
                        { plan: plan.id as PlanId },
                        plan.id,
                      )
                    }
                  >
                    {t("choose")}
                  </Button>
                ))}
            </Card>
          );
        })}
      </div>
      <p className="mt-4 text-xs text-slate-500">{t("legal")}</p>
    </>
  );
}
