"use client";

import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { TextField } from "@/components/ui/field";
import { useSession } from "@/features/session/session-provider";
import { api } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

export function AccountPage() {
  const t = useTranslations("app.account");
  const tr = useTranslations("app.roles");
  const tv = useTranslations("validation");
  const errorMessage = useErrorMessage();
  const { me } = useSession();

  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ next?: string; confirm?: string }>({});
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: typeof fieldErrors = {};
    if (next.length < 12) found.next = tv("passwordLength");
    if (next !== confirm) found.confirm = tv("passwordMismatch");
    setFieldErrors(found);
    if (Object.keys(found).length > 0) return;

    setLoading(true);
    setNotice(null);
    try {
      await api.post("/api/v1/auth/me/password", {
        current_password: current,
        new_password: next,
      });
      setCurrent("");
      setNext("");
      setConfirm("");
      setNotice({ tone: "success", text: t("success") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeader title={t("title")} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="mb-4 text-base font-semibold text-slate-900">{t("profile")}</h2>
          <dl className="space-y-3 text-sm">
            <div>
              <dt className="text-slate-500">{t("email")}</dt>
              <dd className="font-medium text-slate-900">{me.email}</dd>
            </div>
            <div>
              <dt className="text-slate-500">{t("company")}</dt>
              <dd className="font-medium text-slate-900">{me.company.name}</dd>
            </div>
            <div>
              <dt className="text-slate-500">{t("role")}</dt>
              <dd className="font-medium text-slate-900">{tr(me.role)}</dd>
            </div>
          </dl>
        </Card>
        <Card className="p-6">
          <h2 className="mb-4 text-base font-semibold text-slate-900">{t("changePassword")}</h2>
          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
            <TextField
              label={t("currentPassword")}
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
            <TextField
              label={t("newPassword")}
              type="password"
              autoComplete="new-password"
              value={next}
              onChange={(e) => setNext(e.target.value)}
              error={fieldErrors.next}
              maxLength={128}
            />
            <TextField
              label={t("confirmPassword")}
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              error={fieldErrors.confirm}
              maxLength={128}
            />
            <Button type="submit" loading={loading}>
              {t("submit")}
            </Button>
          </form>
        </Card>
      </div>
    </>
  );
}
