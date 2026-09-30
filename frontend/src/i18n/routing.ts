import { defineRouting } from "next-intl/routing";

export const routing = defineRouting({
  locales: ["de", "en"],
  defaultLocale: "de",
  // German URLs stay prefix-free (/login); English uses /en/login.
  localePrefix: "as-needed",
});

export type AppLocale = (typeof routing.locales)[number];
