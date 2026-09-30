import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Locale detection and prefixing only. Authentication is enforced by the API; the app shell
// checks the session client-side (the refresh cookie is scoped to /api and invisible here).
export default createMiddleware(routing);

export const config = {
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
