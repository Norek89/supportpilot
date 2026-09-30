import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { AccountPage } from "@/features/account/account-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.account");
  return { title: t("title") };
}

export default async function Account({ params }: PageProps<"/[locale]/account">) {
  await initPageLocale(params);
  return <AccountPage />;
}
