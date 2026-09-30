import { AppShell } from "@/features/session/app-shell";
import { SessionProvider } from "@/features/session/session-provider";
import { initPageLocale } from "@/i18n/page-locale";

export default async function AppLayout({ children, params }: LayoutProps<"/[locale]">) {
  await initPageLocale(params);
  return (
    <SessionProvider>
      <AppShell>{children}</AppShell>
    </SessionProvider>
  );
}
