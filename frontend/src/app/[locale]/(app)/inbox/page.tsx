import { Suspense } from "react";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { InboxPage } from "@/features/inbox/inbox-page";
import { initPageLocale } from "@/i18n/page-locale";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("app.inbox");
  return { title: t("title") };
}

export default async function Inbox({ params }: PageProps<"/[locale]/inbox">) {
  await initPageLocale(params);
  return (
    <Suspense>
      <InboxPage />
    </Suspense>
  );
}
