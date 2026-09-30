import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { VerifyEmail } from "@/features/auth/verify-email";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth.verify");
  return { title: t("title") };
}

export default async function VerifyEmailPage({ params }: PageProps<"/[locale]/verify-email">) {
  await initPageLocale(params);
  return <VerifyEmail />;
}
