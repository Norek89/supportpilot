"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { Logo } from "@/components/logo";
import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { PlatformAdmin } from "@/lib/api/types";

export function PlatformHome() {
  const t = useTranslations("platform.home");
  const router = useRouter();
  const [admin, setAdmin] = useState<PlatformAdmin | null>(null);

  useEffect(() => {
    api
      .get<PlatformAdmin>("/api/v1/platform/auth/me", "platform")
      .then(setAdmin)
      .catch(() => router.replace("/platform/login"));
  }, [router]);

  async function logout() {
    await api.post("/api/v1/platform/auth/logout", undefined, "platform").catch(() => undefined);
    router.replace("/platform/login");
  }

  if (!admin) {
    return (
      <div className="flex min-h-screen items-center justify-center" role="status">
        <Spinner className="size-6 text-brand-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <Logo />
        <Button variant="ghost" onClick={() => void logout()}>
          {t("logout")}
        </Button>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">
        <PageHeader title={t("title")} subtitle={t("signedInAs", { email: admin.email })} />
        <Alert tone="info">{t("comingSoon")}</Alert>
      </main>
    </div>
  );
}
