import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { WidgetPage } from "@/features/widget/widget-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.widget");
  return { title: t("title") };
}

export default async function Widget({ params }: PageProps<"/[locale]/widget">) {
  await initPageLocale(params);
  return <WidgetPage />;
}
