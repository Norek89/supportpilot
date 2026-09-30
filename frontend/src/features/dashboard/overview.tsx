"use client";

import { useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Card } from "@/components/ui/card";
import { useSession } from "@/features/session/session-provider";
import { Link } from "@/i18n/navigation";

export function Overview() {
  const t = useTranslations("app.dashboard");
  const { me } = useSession();

  const steps = [
    { label: t("stepTeam"), href: "/team" as const, available: me.role === "company_admin" },
    { label: t("stepKnowledge"), href: "/knowledge" as const, available: true },
    { label: t("stepWidget"), href: "/widget" as const, available: me.role === "company_admin" },
  ];

  return (
    <>
      <PageHeader
        title={t("welcome", { name: me.full_name ?? me.email })}
        subtitle={t("intro", { company: me.company.name })}
      />
      <Card className="p-6">
        <h2 className="text-base font-semibold text-slate-900">{t("nextStepsTitle")}</h2>
        <ol className="mt-4 divide-y divide-slate-100">
          {steps.map((step, index) => (
            <li key={step.label} className="flex items-center gap-4 py-3">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-700">
                {index + 1}
              </span>
              <span className="flex-1 text-sm text-slate-800">
                {step.available && step.href ? (
                  <Link href={step.href} className="font-medium text-brand-700 hover:underline">
                    {step.label}
                  </Link>
                ) : (
                  step.label
                )}
              </span>
              <span
                className={
                  step.available
                    ? "rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700"
                    : "rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-500"
                }
              >
                {step.available ? t("available") : t("soon")}
              </span>
            </li>
          ))}
        </ol>
      </Card>
    </>
  );
}
