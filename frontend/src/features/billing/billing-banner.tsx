"use client";

import { useEffect, useState } from "react";
import { useFormatter, useTranslations } from "next-intl";

import { useSession } from "@/features/session/session-provider";
import { Link, usePathname } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { BillingStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";

const TRIAL_WARNING_DAYS = 3;

/** Notice above every page when the subscription needs attention. */
export function BillingBanner() {
  const t = useTranslations("app.billing.banner");
  const format = useFormatter();
  const { me } = useSession();
  const pathname = usePathname();
  const [billing, setBilling] = useState<BillingStatus | null>(null);
  const [trialEndingSoon, setTrialEndingSoon] = useState(false);

  useEffect(() => {
    api.get<BillingStatus>("/api/v1/billing").then(
      (data) => {
        setBilling(data);
        const ends = data.trial_ends_at ? new Date(data.trial_ends_at).getTime() : Infinity;
        setTrialEndingSoon(ends - Date.now() <= TRIAL_WARNING_DAYS * 86_400_000);
      },
      () => setBilling(null),
    );
  }, [pathname]);

  if (!billing?.enabled || pathname === "/billing") return null;
  const isAdmin = me.role === "company_admin";

  let tone: "error" | "warning";
  let text: string;
  if (!billing.active) {
    tone = "error";
    text = t(isAdmin ? "inactiveAdmin" : "inactiveOperator");
  } else if (billing.status === "past_due") {
    tone = "warning";
    text = t(isAdmin ? "pastDueAdmin" : "pastDueOperator");
  } else if (billing.status === "trialing" && billing.trial_ends_at) {
    if (!trialEndingSoon) return null;
    tone = "warning";
    text = t("trialEnding", {
      date: format.dateTime(new Date(billing.trial_ends_at), { dateStyle: "long" }),
    });
  } else {
    return null;
  }

  return (
    <div
      role="status"
      className={cn(
        "mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-3 text-sm ring-1 ring-inset",
        tone === "error"
          ? "bg-red-50 text-red-800 ring-red-200"
          : "bg-amber-50 text-amber-900 ring-amber-200",
      )}
    >
      <span>{text}</span>
      {isAdmin && (
        <Link href="/billing" className="font-medium underline">
          {t("action")}
        </Link>
      )}
    </div>
  );
}
