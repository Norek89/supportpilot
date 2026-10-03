import { Suspense } from "react";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { BillingPage } from "@/features/billing/billing-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.billing");
  return { title: t("title") };
}

export default async function Billing({ params }: PageProps<"/[locale]/billing">) {
  await initPageLocale(params);
  return (
    <Suspense>
      <BillingPage />
    </Suspense>
  );
}
