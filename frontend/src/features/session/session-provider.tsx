"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useTranslations } from "next-intl";

import { Spinner } from "@/components/ui/spinner";
import { usePathname, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { Me } from "@/lib/api/types";

interface SessionValue {
  me: Me;
  reload: () => Promise<void>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside <SessionProvider>");
  return value;
}

/** Loads the signed-in user; redirects to the login page when there is no valid session. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const t = useTranslations("common");
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);

  // The page the user wanted; used as the post-login target if the session is missing.
  const [entryPath] = useState(pathname);

  const load = useCallback(
    () =>
      api.get<Me>("/api/v1/auth/me").then(setMe, () => {
        router.replace(`/login?next=${encodeURIComponent(entryPath)}`);
      }),
    [router, entryPath],
  );

  useEffect(() => {
    // Only on mount; navigating inside the app keeps the loaded session.
    void load();
  }, [load]);

  const logout = useCallback(async () => {
    await api.post("/api/v1/auth/logout").catch(() => undefined);
    router.replace("/login");
  }, [router]);

  if (!me) {
    return (
      <div className="flex min-h-screen items-center justify-center text-slate-500" role="status">
        <Spinner className="size-6 text-brand-600" />
        <span className="sr-only">{t("loading")}</span>
      </div>
    );
  }

  return (
    <SessionContext.Provider value={{ me, reload: load, logout }}>
      {children}
    </SessionContext.Provider>
  );
}
