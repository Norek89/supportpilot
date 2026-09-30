"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { AuthHeading } from "@/components/auth-heading";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Link } from "@/i18n/navigation";
import { api, ApiError } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

const PASSWORD_MIN_LENGTH = 12;

/** Shared by "reset password" and "accept invitation": both set a password via a mailed token. */
export function SetPasswordForm({ mode }: { mode: "reset" | "invitation" }) {
  const tr = useTranslations("auth.reset");
  const ti = useTranslations("auth.invitation");
  const tv = useTranslations("validation");
  const tc = useTranslations("common");
  const errorMessage = useErrorMessage();
  const searchParams = useSearchParams();

  // Keep the token in memory and strip it from the URL right away.
  const [token] = useState(() => searchParams.get("token"));
  const text =
    mode === "reset"
      ? { title: tr("title"), submit: tr("submit"), success: tr("success"), subtitle: undefined }
      : {
          title: ti("title"),
          submit: ti("submit"),
          success: ti("success"),
          subtitle: ti("subtitle"),
        };
  useEffect(() => {
    if (token) window.history.replaceState(null, "", window.location.pathname);
  }, [token]);

  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ password?: string; confirm?: string }>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: typeof fieldErrors = {};
    if (password.length < PASSWORD_MIN_LENGTH) found.password = tv("passwordLength");
    if (password !== confirm) found.confirm = tv("passwordMismatch");
    setFieldErrors(found);
    if (Object.keys(found).length > 0) return;

    setLoading(true);
    setError(null);
    try {
      if (mode === "reset") {
        await api.post("/api/v1/auth/password/reset", { token, password });
      } else {
        await api.post("/api/v1/auth/invitation/accept", {
          token,
          password,
          full_name: fullName.trim() || null,
        });
      }
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  const backLink = (
    <p className="mt-6 text-center text-sm">
      <Link href="/login" className="font-medium text-brand-700 hover:underline">
        {tc("backToLogin")}
      </Link>
    </p>
  );

  if (!token) {
    return (
      <>
        <AuthHeading title={text.title} />
        <Alert tone="error">{errorMessage(new ApiError(400, "invalid_token", ""))}</Alert>
        {backLink}
      </>
    );
  }

  if (done) {
    return (
      <>
        <AuthHeading title={text.title} />
        <Alert tone="success">{text.success}</Alert>
        {backLink}
      </>
    );
  }

  return (
    <>
      <AuthHeading title={text.title} subtitle={text.subtitle} />
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        {error !== null && <Alert tone="error">{errorMessage(error)}</Alert>}
        {mode === "invitation" && (
          <TextField
            label={ti("fullName")}
            name="name"
            autoComplete="name"
            optional
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            maxLength={200}
          />
        )}
        <TextField
          label={tr("password")}
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={fieldErrors.password}
          maxLength={128}
        />
        <TextField
          label={tr("confirm")}
          type="password"
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={fieldErrors.confirm}
          maxLength={128}
        />
        <Button type="submit" fullWidth loading={loading}>
          {text.submit}
        </Button>
      </form>
    </>
  );
}
