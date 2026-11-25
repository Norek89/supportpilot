import { Suspense } from "react";
import { Check } from "lucide-react";
import { cookies } from "next/headers";
import { getTranslations } from "next-intl/server";

import { LocaleSwitcher } from "@/components/locale-switcher";
import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { initPageLocale } from "@/i18n/page-locale";
import { parseTheme, THEME_COOKIE } from "@/lib/theme";

export default async function AuthLayout({ children, params }: LayoutProps<"/[locale]">) {
  await initPageLocale(params);
  const t = await getTranslations("auth.hero");
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col bg-surface">
        <header className="flex items-center justify-between gap-4 px-6 py-5 sm:px-10">
          <Logo />
          <div className="flex items-center gap-3">
            <ThemeToggle initial={theme} />
            <Suspense>
              <LocaleSwitcher />
            </Suspense>
          </div>
        </header>
        <main className="flex flex-1 items-start justify-center px-6 pt-6 pb-16 sm:items-center sm:px-10 sm:pt-0">
          <div className="w-full max-w-sm">
            <Suspense>{children}</Suspense>
          </div>
        </main>
      </div>

      {/* Showcase (large screens only) */}
      <aside className="relative hidden overflow-hidden bg-gradient-to-br from-brand-600 via-[#2b44c8] to-[#1a2580] p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div
          aria-hidden="true"
          className="absolute -top-40 -right-40 size-[520px] rounded-full bg-accent-500/40 blur-3xl"
        />
        <div className="relative max-w-md space-y-4">
          <h2 className="text-3xl leading-tight font-semibold tracking-tight text-balance">
            {t("title")}
          </h2>
          <p className="text-pretty text-white/80">{t("text")}</p>
        </div>

        <div className="relative max-w-sm space-y-2 rounded-2xl bg-white/10 p-4 ring-1 ring-white/20 backdrop-blur-sm">
          <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-white/80 px-4 py-2.5 text-sm text-slate-900">
            {t("question")}
          </p>
          <div className="w-fit max-w-[90%] rounded-2xl rounded-bl-md bg-white px-4 py-2.5 text-sm text-slate-900">
            <p>{t("answer")}</p>
            <p className="mt-2 inline-flex rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
              {t("source")}
            </p>
          </div>
        </div>

        <ul className="relative space-y-2 text-sm text-white/90">
          {(["point1", "point2", "point3"] as const).map((key) => (
            <li key={key} className="flex items-center gap-2">
              <span className="flex size-5 items-center justify-center rounded-full bg-white/20">
                <Check aria-hidden="true" className="size-3.5" />
              </span>
              {t(key)}
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
