import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const isDev = process.env.NODE_ENV === "development";

// Pages get a nonce-based Content Security Policy per request (src/proxy.ts). Everything
// else served here (static files) gets this restrictive fallback.
const fallbackContentSecurityPolicy =
  "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  async headers() {
    return [
      {
        // Static files and other non-page responses (pages are handled in src/proxy.ts).
        source: "/:path(.*\\..*)",
        headers: [{ key: "Content-Security-Policy", value: fallbackContentSecurityPolicy }],
      },
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
      {
        // Chat widget script embedded on customer websites.
        source: "/widget/:file*",
        headers: [
          { key: "Cache-Control", value: "public, max-age=300" },
          { key: "Cross-Origin-Resource-Policy", value: "cross-origin" },
        ],
      },
    ];
  },
  // In local development (`npm run dev`) the API is proxied to the backend so that the
  // browser sees a single origin, exactly like behind Caddy in production.
  async rewrites() {
    if (!isDev) return [];
    const target = process.env.API_PROXY_TARGET ?? "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${target}/api/:path*` }];
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
