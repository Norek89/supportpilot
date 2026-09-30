"use client";

import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { AuthHeading } from "@/components/auth-heading";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Link, useRouter } from "@/i18n/navigation";
import { api, ApiError } from "@/lib/api/client";
import type { Me } from "@/lib/api/types";
import { safeRedirectTarget } from "@/lib/safe-redirect";
import { useErrorMessage } from "@/lib/use-error-message";

export function LoginForm() {
  const t = useTranslations("auth.login");
  const errorMessage = useErrorMessage();
  const router = useRouter();
  const searchParams = useSearchParams();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [resent, setResent] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setResent(false);
    try {
      await api.post<Me>("/api/v1/auth/login", { email, password });
      router.replace(safeRedirectTarget(searchParams.get("next")));
    } catch (err) {
      setError(err);
      setLoading(false);
    }
  }

  async function resendVerification() {
    await api.post("/api/v1/auth/verify-email/resend", { email }).catch(() => undefined);
    setResent(true);
  }

  const notVerified = error instanceof ApiError && error.code === "email_not_verified";

  return (
    <>
      <AuthHeading title={t("title")} subtitle={t("subtitle")} />
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        {error !== null && (
          <Alert tone="error">
            <p>{errorMessage(error)}</p>
            {notVerified && !resent && (
              <button
                type="button"
                onClick={resendVerification}
                className="mt-2 font-medium underline underline-offset-2"
              >
                {t("resend")}
              </button>
            )}
          </Alert>
        )}
        {resent && <Alert tone="success">{t("resent")}</Alert>}
        <TextField
          label={t("email")}
          type="email"
          name="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <div className="space-y-2">
          <TextField
            label={t("password")}
            type="password"
            name="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <div className="text-right">
            <Link
              href="/forgot-password"
              className="text-sm font-medium text-brand-700 hover:underline"
            >
              {t("forgot")}
            </Link>
          </div>
        </div>
        <Button type="submit" fullWidth loading={loading}>
          {t("submit")}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-600">
        {t("noAccount")}{" "}
        <Link href="/register" className="font-medium text-brand-700 hover:underline">
          {t("register")}
        </Link>
      </p>
    </>
  );
}
