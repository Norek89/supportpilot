import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { TeamPage } from "@/features/team/team-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.team");
  return { title: t("title") };
}

export default async function Team({ params }: PageProps<"/[locale]/team">) {
  await initPageLocale(params);
  return <TeamPage />;
}
