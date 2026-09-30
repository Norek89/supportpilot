import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { KnowledgePage } from "@/features/knowledge/knowledge-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.knowledge");
  return { title: t("title") };
}

export default async function Knowledge({ params }: PageProps<"/[locale]/knowledge">) {
  await initPageLocale(params);
  return <KnowledgePage />;
}
