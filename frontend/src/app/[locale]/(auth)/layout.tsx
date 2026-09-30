import { Suspense } from "react";

import { Card } from "@/components/ui/card";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { initPageLocale } from "@/i18n/page-locale";

export default async function AuthLayout({ children, params }: LayoutProps<"/[locale]">) {
  await initPageLocale(params);

  return (
    <div className="flex min-h-screen flex-col bg-gradient-to-b from-brand-50 to-slate-50">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-4 py-5 sm:px-6">
        <Logo />
        <Suspense>
          <LocaleSwitcher />
        </Suspense>
      </header>
      <main className="flex flex-1 items-start justify-center px-4 pt-6 pb-16 sm:pt-12">
        <Card className="w-full max-w-md p-6 sm:p-8">
          <Suspense>{children}</Suspense>
        </Card>
      </main>
    </div>
  );
}
