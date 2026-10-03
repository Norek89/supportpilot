import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { TicketsPage } from "@/features/tickets/tickets-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.tickets");
  return { title: t("title") };
}

export default async function Tickets({ params }: PageProps<"/[locale]/tickets">) {
  await initPageLocale(params);
  return <TicketsPage />;
}
