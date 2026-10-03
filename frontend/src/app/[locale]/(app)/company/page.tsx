import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { CompanyPage } from "@/features/company/company-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.company");
  return { title: t("title") };
}

export default async function Company({ params }: PageProps<"/[locale]/company">) {
  await initPageLocale(params);
  return <CompanyPage />;
}
