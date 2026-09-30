"use client";

import { useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { AuthHeading } from "@/components/auth-heading";
import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

type State = { status: "pending" } | { status: "success" } | { status: "error"; message: string };

export function VerifyEmail() {
  const t = useTranslations("auth.verify");
  const tc = useTranslations("common");
  const errorMessage = useErrorMessage();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const started = useRef(false);
  const [state, setState] = useState<State>(
    token ? { status: "pending" } : { status: "error", message: t("missingToken") },
  );

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true; // tokens are single-use: never submit twice (StrictMode)
    // Remove the token from the address bar and browser history.
    window.history.replaceState(null, "", window.location.pathname);
    api
      .post("/api/v1/auth/verify-email", { token })
      .then(() => setState({ status: "success" }))
      .catch((err: unknown) => setState({ status: "error", message: errorMessage(err) }));
  }, [token, errorMessage]);

  return (
    <>
      <AuthHeading title={t("title")} />
      {state.status === "pending" && (
        <p className="flex items-center gap-3 text-sm text-slate-600" role="status">
          <Spinner className="size-5 text-brand-600" />
          {t("verifying")}
        </p>
      )}
      {state.status === "success" && <Alert tone="success">{t("success")}</Alert>}
      {state.status === "error" && <Alert tone="error">{state.message}</Alert>}
      {state.status !== "pending" && (
        <p className="mt-6 text-center text-sm">
          <Link href="/login" className="font-medium text-brand-700 hover:underline">
            {tc("backToLogin")}
          </Link>
        </p>
      )}
    </>
  );
}
