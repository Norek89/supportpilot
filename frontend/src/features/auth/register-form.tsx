"use client";

import { useState, type FormEvent } from "react";
import { useLocale, useTranslations } from "next-intl";

import { AuthHeading } from "@/components/auth-heading";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox, TextField } from "@/components/ui/field";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

const PASSWORD_MIN_LENGTH = 12;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type Errors = Partial<Record<"companyName" | "email" | "password" | "terms", string>>;

export function RegisterForm() {
  const t = useTranslations("auth.register");
  const tv = useTranslations("validation");
  const errorMessage = useErrorMessage();
  const locale = useLocale();

  const [companyName, setCompanyName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);

  function validate(): Errors {
    const next: Errors = {};
    if (companyName.trim().length < 2) next.companyName = tv("required");
    if (!EMAIL_PATTERN.test(email)) next.email = tv("email");
    if (password.length < PASSWORD_MIN_LENGTH) next.password = tv("passwordLength");
    if (!acceptTerms) next.terms = tv("terms");
    return next;
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validate();
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setLoading(true);
    setError(null);
    try {
      await api.post("/api/v1/auth/register", {
        company_name: companyName.trim(),
        full_name: fullName.trim() || null,
        email,
        password,
        locale,
        accept_terms: true,
      });
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  if (done) {
    return (
      <>
        <AuthHeading title={t("successTitle")} />
        <Alert tone="success">{t("successText", { email })}</Alert>
        <p className="mt-6 text-center text-sm">
          <Link href="/login" className="font-medium text-brand-700 hover:underline">
            {t("login")}
          </Link>
        </p>
      </>
    );
  }

  return (
    <>
      <AuthHeading title={t("title")} subtitle={t("subtitle")} />
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        {error !== null && <Alert tone="error">{errorMessage(error)}</Alert>}
        <TextField
          label={t("companyName")}
          name="organization"
          autoComplete="organization"
          value={companyName}
          onChange={(e) => setCompanyName(e.target.value)}
          error={errors.companyName}
          maxLength={200}
        />
        <TextField
          label={t("fullName")}
          name="name"
          autoComplete="name"
          optional
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          maxLength={200}
        />
        <TextField
          label={t("email")}
          type="email"
          name="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
        />
        <TextField
          label={t("password")}
          type="password"
          name="new-password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          hint={t("passwordHint")}
          error={errors.password}
          minLength={PASSWORD_MIN_LENGTH}
          maxLength={128}
        />
        <Checkbox
          label={t("acceptTerms")}
          checked={acceptTerms}
          onChange={(e) => setAcceptTerms(e.target.checked)}
          error={errors.terms}
        />
        <Button type="submit" fullWidth loading={loading}>
          {t("submit")}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-600">
        {t("haveAccount")}{" "}
        <Link href="/login" className="font-medium text-brand-700 hover:underline">
          {t("login")}
        </Link>
      </p>
    </>
  );
}
