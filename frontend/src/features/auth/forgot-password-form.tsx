"use client";

import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";

import { AuthHeading } from "@/components/auth-heading";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

export function ForgotPasswordForm() {
  const t = useTranslations("auth.forgot");
  const tc = useTranslations("common");
  const tl = useTranslations("auth.login");
  const errorMessage = useErrorMessage();
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.post("/api/v1/auth/password/forgot", { email });
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <AuthHeading title={t("title")} subtitle={done ? undefined : t("subtitle")} />
      {done ? (
        <Alert tone="success">{t("success")}</Alert>
      ) : (
        <form onSubmit={onSubmit} className="space-y-5">
          {error !== null && <Alert tone="error">{errorMessage(error)}</Alert>}
          <TextField
            label={tl("email")}
            type="email"
            name="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Button type="submit" fullWidth loading={loading}>
            {t("submit")}
          </Button>
        </form>
      )}
      <p className="mt-6 text-center text-sm">
        <Link href="/login" className="font-medium text-brand-700 hover:underline">
          {tc("backToLogin")}
        </Link>
      </p>
    </>
  );
}
