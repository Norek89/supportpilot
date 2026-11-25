/** Colour theme chosen by the user; stored in a cookie so the server renders it directly. */
export type Theme = "system" | "light" | "dark";

export const THEME_COOKIE = "sp_theme";

export function parseTheme(value: string | undefined): Theme {
  return value === "light" || value === "dark" ? value : "system";
}
