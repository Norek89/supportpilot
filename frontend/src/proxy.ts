import { NextRequest, type NextResponse } from "next/server";
import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Locale detection/prefixing and the per-request Content Security Policy. Authentication is
// enforced by the API; the app shell checks the session client-side (the refresh cookie is
// scoped to /api and invisible here).
const handleI18nRouting = createMiddleware(routing);

const isDev = process.env.NODE_ENV === "development";

/**
 * Nonce-based CSP: only scripts carrying this request's nonce (Next.js adds it to its own
 * scripts) and scripts they load ('strict-dynamic') may run - injected inline scripts never.
 * Styles keep 'unsafe-inline' because React style attributes cannot carry a nonce; style
 * injection cannot execute code.
 */
function contentSecurityPolicy(nonce: string): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ].join("; ");
}

export default function proxy(request: NextRequest): NextResponse {
  const nonce = btoa(crypto.randomUUID());
  const csp = contentSecurityPolicy(nonce);
  // Next.js reads the nonce from the request's CSP header while rendering.
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", csp);
  const response = handleI18nRouting(new NextRequest(request, { headers }));
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
