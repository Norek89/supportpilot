/** Only allow same-site relative paths as post-login targets (prevents open redirects). */
export function safeRedirectTarget(value: string | null, fallback = "/dashboard"): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return fallback;
  }
  return value;
}
