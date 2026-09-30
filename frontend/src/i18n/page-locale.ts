import { hasLocale } from "next-intl";
import { setRequestLocale } from "next-intl/server";

import { routing, type AppLocale } from "./routing";

/** Enables static rendering for a page/layout and returns the validated locale. */
export async function initPageLocale(params: Promise<{ locale: string }>): Promise<AppLocale> {
  const { locale } = await params;
  const valid = hasLocale(routing.locales, locale) ? locale : routing.defaultLocale;
  setRequestLocale(valid);
  return valid;
}
