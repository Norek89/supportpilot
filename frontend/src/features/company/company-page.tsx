"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useFormatter, useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SelectField, TextField } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { Link } from "@/i18n/navigation";
import { api, ApiError } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/use-error-message";

interface CompanySettings {
  retention_days: number;
  deletion_scheduled_for: string | null;
}

const RETENTION_OPTIONS = [30, 90, 180, 365, 730, 1095];
const EXPORT_PATH = "/api/v1/company/export";

type Notice = { tone: "success" | "error"; text: string } | null;

/** Downloads the export; on an expired access token the session is refreshed once. */
async function downloadExport(): Promise<void> {
  let response = await fetch(EXPORT_PATH, { credentials: "same-origin" });
  if (response.status === 401) {
    await api.get("/api/v1/auth/me"); // refreshes the session (or throws)
    response = await fetch(EXPORT_PATH, { credentials: "same-origin" });
  }
  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as {
      error?: { code?: string; message?: string };
    } | null;
    throw new ApiError(
      response.status,
      data?.error?.code ?? "unknown",
      data?.error?.message ?? "Error",
    );
  }
  const name =
    /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ??
    "supportpilot-export.zip";
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

export function CompanyPage() {
  const t = useTranslations("app.company");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const isAdmin = me.role === "company_admin";

  const [settings, setSettings] = useState<CompanySettings | null>(null);
  const [retention, setRetention] = useState<number>(180);
  const [notice, setNotice] = useState<Notice>(null);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [scheduledFor, setScheduledFor] = useState<string | null>(null);

  useEffect(() => {
    if (!isAdmin) return;
    api.get<CompanySettings>("/api/v1/company/settings").then(
      (data) => {
        setSettings(data);
        setRetention(data.retention_days);
      },
      (err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }),
    );
  }, [isAdmin, errorMessage]);

  if (!isAdmin) {
    return (
      <>
        <PageHeader title={t("title")} />
        <Alert tone="info">{t("adminsOnly")}</Alert>
      </>
    );
  }

  if (scheduledFor) {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <h1 className="text-xl font-semibold text-slate-900">{t("deletion.doneTitle")}</h1>
        <p className="mt-3 text-sm text-slate-700">
          {t("deletion.doneText", {
            date: format.dateTime(new Date(scheduledFor), { dateStyle: "long" }),
          })}
        </p>
        <Link href="/login" className="mt-6 inline-block text-sm font-medium text-brand-700">
          {t("deletion.toLogin")}
        </Link>
      </Card>
    );
  }

  async function saveRetention(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      const data = await api.patch<CompanySettings>("/api/v1/company/settings", {
        retention_days: retention,
      });
      setSettings(data);
      setNotice({ tone: "success", text: t("retention.saved") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  async function exportData() {
    setExporting(true);
    setNotice(null);
    try {
      await downloadExport();
      setNotice({ tone: "success", text: t("export.done") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setExporting(false);
    }
  }

  const options = RETENTION_OPTIONS.includes(retention)
    ? RETENTION_OPTIONS
    : [...RETENTION_OPTIONS, retention].sort((a, b) => a - b);

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("subtitle", { company: me.company.name })} />
      {notice && (
        <Alert tone={notice.tone} className="mb-6">
          {notice.text}
        </Alert>
      )}
      {settings === null ? (
        <div className="flex justify-center p-10" role="status">
          <Spinner className="size-6 text-brand-600" />
        </div>
      ) : (
        <div className="space-y-6">
          <Card className="p-6">
            <h2 className="text-base font-semibold text-slate-900">{t("retention.title")}</h2>
            <p className="mt-1 text-sm text-slate-600">{t("retention.text")}</p>
            <form onSubmit={saveRetention} className="mt-4 flex flex-wrap items-end gap-4">
              <SelectField
                label={t("retention.label")}
                value={String(retention)}
                onChange={(e) => setRetention(Number(e.target.value))}
                options={options.map((days) => ({
                  value: String(days),
                  label: t("retention.days", { count: days }),
                }))}
              />
              <Button
                type="submit"
                loading={saving}
                disabled={retention === settings.retention_days}
              >
                {t("retention.save")}
              </Button>
            </form>
          </Card>

          <Card className="p-6">
            <h2 className="text-base font-semibold text-slate-900">{t("export.title")}</h2>
            <p className="mt-1 text-sm text-slate-600">{t("export.text")}</p>
            <Button className="mt-4" variant="secondary" loading={exporting} onClick={exportData}>
              {t("export.button")}
            </Button>
          </Card>

          <DeletionCard companyName={me.company.name} onScheduled={setScheduledFor} />
        </div>
      )}
    </>
  );
}

function DeletionCard({
  companyName,
  onScheduled,
}: {
  companyName: string;
  onScheduled: (date: string) => void;
}) {
  const t = useTranslations("app.company.deletion");
  const errorMessage = useErrorMessage();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ deletion_scheduled_for: string }>(
        "/api/v1/company/deletion",
        { company_name: name.trim(), password },
      );
      onScheduled(result.deletion_scheduled_for);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="p-6 ring-red-200">
      <h2 className="text-base font-semibold text-red-800">{t("title")}</h2>
      <p className="mt-1 text-sm text-slate-700">{t("text")}</p>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
        <li>{t("effectImmediate")}</li>
        <li>{t("effectGrace")}</li>
        <li>{t("effectFinal")}</li>
      </ul>
      {!open ? (
        <Button className="mt-4" variant="danger" onClick={() => setOpen(true)}>
          {t("start")}
        </Button>
      ) : (
        <form onSubmit={submit} className="mt-4 max-w-md space-y-4">
          <Alert tone="error">{t("exportFirst")}</Alert>
          {error && <Alert tone="error">{error}</Alert>}
          <TextField
            label={t("nameLabel", { company: companyName })}
            value={name}
            autoComplete="off"
            required
            onChange={(e) => setName(e.target.value)}
          />
          <TextField
            label={t("passwordLabel")}
            type="password"
            autoComplete="current-password"
            value={password}
            required
            onChange={(e) => setPassword(e.target.value)}
          />
          <div className="flex gap-2">
            <Button
              type="submit"
              variant="danger"
              loading={busy}
              disabled={name.trim() !== companyName.trim() || !password}
            >
              {t("confirm")}
            </Button>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              {t("cancel")}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
