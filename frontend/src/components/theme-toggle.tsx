"use client";

import { useState } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { useTranslations } from "next-intl";

import { cn } from "@/lib/cn";
import { parseTheme, THEME_COOKIE, type Theme } from "@/lib/theme";

const OPTIONS = [
  { value: "light", Icon: Sun },
  { value: "dark", Icon: Moon },
  { value: "system", Icon: Monitor },
] as const;

function readThemeCookie(): Theme {
  if (typeof document === "undefined") return "system";
  const entry = document.cookie.split("; ").find((c) => c.startsWith(`${THEME_COOKIE}=`));
  return parseTheme(entry?.split("=")[1]);
}

/** Applies the theme to the page and remembers it for the next visit (one year). */
function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
  document.cookie = `${THEME_COOKIE}=${theme}; path=/; max-age=31536000; samesite=lax`;
}

/**
 * Light / dark / system. Stored in a cookie so the server renders the right theme on the first
 * paint (no flash, and no inline script that the strict CSP would have to allow).
 */
export function ThemeToggle({ initial }: { initial?: Theme }) {
  const t = useTranslations("common.theme");
  // Without a server-provided value (client-only render) the cookie is read directly.
  const [theme, setTheme] = useState<Theme>(() => initial ?? readThemeCookie());

  function choose(next: Theme) {
    setTheme(next);
    applyTheme(next);
  }

  return (
    <div
      role="radiogroup"
      aria-label={t("label")}
      className="inline-flex rounded-lg bg-slate-100 p-0.5 ring-1 ring-slate-200"
    >
      {OPTIONS.map(({ value, Icon }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={theme === value}
          aria-label={t(value)}
          title={t(value)}
          onClick={() => choose(value)}
          className={cn(
            "rounded-md p-1.5 text-slate-500 hover:text-slate-900",
            theme === value && "bg-surface text-slate-900 shadow-sm",
          )}
        >
          <Icon aria-hidden="true" className="size-4" />
        </button>
      ))}
    </div>
  );
}
