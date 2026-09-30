import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Overview } from "@/features/dashboard/overview";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.dashboard");
  return { title: t("title") };
}

export default async function DashboardPage({ params }: PageProps<"/[locale]/dashboard">) {
  await initPageLocale(params);
  return <Overview />;
}
