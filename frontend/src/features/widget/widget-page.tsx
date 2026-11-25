"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Checkbox, SelectField, TextAreaField, TextField } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { WidgetChannel } from "@/lib/api/types";
import { useErrorMessage } from "@/lib/use-error-message";

type Notice = { tone: "success" | "error" | "info"; text: string } | null;

const PREVIEW_SCRIPT_ID = "supportpilot-widget-preview";

function embedCode(origin: string, key: string): string {
  return `<script src="${origin}/widget/v1.js" data-key="${key}" defer></script>`;
}

export function WidgetPage() {
  const t = useTranslations("app.widget");
  const confirm = useConfirm();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const router = useRouter();

  const [channel, setChannel] = useState<WidgetChannel | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [origins, setOrigins] = useState("");
  const [look, setLook] = useState<WidgetChannel["settings"] | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [preview, setPreview] = useState(false);
  const [origin, setOrigin] = useState("");

  function apply(data: WidgetChannel) {
    setChannel(data);
    setEnabled(data.is_enabled);
    setOrigins(data.allowed_origins.join("\n"));
    setLook(data.settings);
  }

  const isAdmin = me.role === "company_admin";
  useEffect(() => {
    if (!isAdmin) {
      router.replace("/dashboard");
      return;
    }
    api.get<WidgetChannel>("/api/v1/channels/widget").then(
      (data) => {
        setOrigin(window.location.origin);
        apply(data);
      },
      (err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }),
    );
  }, [isAdmin, router, errorMessage]);

  // Remove the preview widget when leaving the page.
  useEffect(
    () => () => {
      document.getElementById(PREVIEW_SCRIPT_ID)?.remove();
      document.getElementById("supportpilot-widget")?.remove();
    },
    [],
  );

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!look) return;
    setSaving(true);
    setNotice(null);
    try {
      const data = await api.patch<WidgetChannel>("/api/v1/channels/widget", {
        is_enabled: enabled,
        allowed_origins: origins
          .split(/\s+/)
          .map((o) => o.trim())
          .filter(Boolean),
        settings: { ...look, privacy_url: look.privacy_url?.trim() || null },
      });
      apply(data);
      setNotice({ tone: "success", text: t("saved") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  async function rotate() {
    if (!(await confirm({ title: t("rotateConfirm"), danger: true }))) return;
    try {
      apply(await api.post<WidgetChannel>("/api/v1/channels/widget/rotate-key"));
      setNotice({ tone: "info", text: t("rotated") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    }
  }

  async function copy() {
    if (!channel) return;
    await navigator.clipboard.writeText(embedCode(origin, channel.public_key));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }

  function startPreview() {
    if (!channel || document.getElementById(PREVIEW_SCRIPT_ID)) return;
    const script = document.createElement("script");
    script.id = PREVIEW_SCRIPT_ID;
    script.src = "/widget/v1.js";
    script.defer = true;
    script.dataset.key = channel.public_key;
    document.body.append(script);
    setPreview(true);
  }

  if (!channel || !look) {
    return (
      <div className="flex justify-center p-10">
        {notice ? (
          <Alert tone="error">{notice.text}</Alert>
        ) : (
          <Spinner className="size-6 text-brand-600" />
        )}
      </div>
    );
  }

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("subtitle")} />
      {notice && (
        <Alert tone={notice.tone} className="mb-6">
          {notice.text}
        </Alert>
      )}
      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card className="p-6">
          <form onSubmit={onSubmit} className="space-y-5">
            <fieldset className="space-y-3">
              <legend className="text-base font-semibold text-slate-900">{t("status")}</legend>
              <Checkbox
                label={t("enabled")}
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
              />
              <TextAreaField
                label={t("domains")}
                hint={t("domainsHint")}
                value={origins}
                onChange={(e) => setOrigins(e.target.value)}
                rows={3}
                placeholder="https://www.ihre-firma.de"
              />
              {enabled && !origins.trim() && <Alert tone="info">{t("needsDomain")}</Alert>}
            </fieldset>

            <fieldset className="space-y-4">
              <legend className="text-base font-semibold text-slate-900">{t("look")}</legend>
              <TextField
                label={t("chatTitle")}
                value={look.title}
                maxLength={60}
                onChange={(e) => setLook({ ...look, title: e.target.value })}
              />
              <TextAreaField
                label={t("greeting")}
                value={look.greeting}
                maxLength={300}
                rows={2}
                required
                onChange={(e) => setLook({ ...look, greeting: e.target.value })}
              />
              <div className="grid gap-4 sm:grid-cols-[auto_1fr]">
                <div className="space-y-1.5">
                  <label
                    htmlFor="widget-color"
                    className="block text-sm font-medium text-slate-800"
                  >
                    {t("color")}
                  </label>
                  <input
                    id="widget-color"
                    type="color"
                    value={look.color}
                    onChange={(e) => setLook({ ...look, color: e.target.value })}
                    className="h-10 w-full cursor-pointer rounded-lg border border-slate-300 bg-surface p-1"
                  />
                </div>
                <SelectField
                  label={t("position")}
                  value={look.position}
                  onChange={(e) =>
                    setLook({ ...look, position: e.target.value as "right" | "left" })
                  }
                  options={[
                    { value: "right", label: t("positions.right") },
                    { value: "left", label: t("positions.left") },
                  ]}
                />
              </div>
              <TextField
                label={t("privacyUrl")}
                hint={t("privacyHint")}
                optional
                type="url"
                value={look.privacy_url ?? ""}
                onChange={(e) => setLook({ ...look, privacy_url: e.target.value })}
              />
            </fieldset>
            <Button type="submit" loading={saving}>
              {t("save")}
            </Button>
          </form>
        </Card>

        <div className="space-y-6">
          <Card className="p-6">
            <h2 className="text-base font-semibold text-slate-900">{t("embed")}</h2>
            <p className="mt-1 text-sm text-slate-600">{t("embedHint")}</p>
            <pre
              className="mt-3 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100"
              aria-label={t("embed")}
            >
              <code>{embedCode(origin, channel.public_key)}</code>
            </pre>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" onClick={() => void copy()}>
                {copied ? t("copied") : t("copy")}
              </Button>
              <Button variant="danger" size="sm" onClick={() => void rotate()}>
                {t("rotate")}
              </Button>
            </div>
          </Card>
          <Card className="p-6">
            <h2 className="text-base font-semibold text-slate-900">{t("preview")}</h2>
            <p className="mt-1 text-sm text-slate-600">{t("previewHint")}</p>
            <div className="mt-3">
              {preview ? (
                <Alert tone="info">{t("previewActive")}</Alert>
              ) : (
                <Button variant="secondary" size="sm" onClick={startPreview}>
                  {t("preview")}
                </Button>
              )}
            </div>
            <p className="mt-4 text-xs text-slate-500">{t("legal")}</p>
          </Card>
        </div>
      </div>
    </>
  );
}
