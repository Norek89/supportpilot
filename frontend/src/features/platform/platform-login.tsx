"use client";

import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";

import { AuthHeading } from "@/components/auth-heading";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

export function PlatformLogin() {
  const t = useTranslations("platform.login");
  const tl = useTranslations("auth.login");
  const errorMessage = useErrorMessage();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.post("/api/v1/platform/auth/login", { email, password }, "platform");
      router.replace("/platform");
    } catch (err) {
      setError(err);
      setLoading(false);
    }
  }

  return (
    <>
      <AuthHeading title={t("title")} subtitle={t("subtitle")} />
      <form onSubmit={onSubmit} className="space-y-5">
        {error !== null && <Alert tone="error">{errorMessage(error)}</Alert>}
        <TextField
          label={tl("email")}
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <TextField
          label={tl("password")}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" fullWidth loading={loading}>
          {tl("submit")}
        </Button>
      </form>
    </>
  );
}
