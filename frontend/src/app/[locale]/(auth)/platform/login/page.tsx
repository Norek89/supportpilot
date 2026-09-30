import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { PlatformLogin } from "@/features/platform/platform-login";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("platform.login");
  return { title: t("title") };
}

export default async function PlatformLoginPage({ params }: PageProps<"/[locale]/platform/login">) {
  await initPageLocale(params);
  return <PlatformLogin />;
}
