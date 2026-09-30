import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { SetPasswordForm } from "@/features/auth/set-password-form";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth.reset");
  return { title: t("title") };
}

export default async function ResetPasswordPage({ params }: PageProps<"/[locale]/reset-password">) {
  await initPageLocale(params);
  return <SetPasswordForm mode="reset" />;
}
