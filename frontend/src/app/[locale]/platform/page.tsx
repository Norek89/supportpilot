import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { PlatformHome } from "@/features/platform/platform-home";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("platform.home");
  return { title: t("title") };
}

export default async function PlatformPage({ params }: PageProps<"/[locale]/platform">) {
  await initPageLocale(params);
  return <PlatformHome />;
}
