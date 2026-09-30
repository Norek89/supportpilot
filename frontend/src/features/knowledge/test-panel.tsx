"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useFormatter, useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SelectField, TextAreaField } from "@/components/ui/field";
import { useSession } from "@/features/session/session-provider";
import { api } from "@/lib/api/client";
import type { AISettings, AnswerPreview } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

export function TestPanel() {
  const { me } = useSession();
  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <AskCard />
      {me.role === "company_admin" && <SettingsCard />}
    </div>
  );
}

function AskCard() {
  const t = useTranslations("app.knowledge.test");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnswerPreview | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    try {
      setResult(await api.post<AnswerPreview>("/api/v1/knowledge/test-query", { question }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  const percent = (value: number) =>
    format.number(value, { style: "percent", maximumFractionDigits: 0 });

  return (
    <div className="space-y-6">
      <Card className="p-6">
        <p className="mb-4 text-sm text-slate-600">{t("intro")}</p>
        <form onSubmit={onSubmit} className="space-y-4">
          <TextAreaField
            label={t("question")}
            placeholder={t("placeholder")}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={2000}
            rows={3}
            required
          />
          <Button type="submit" loading={loading}>
            {loading ? t("asking") : t("ask")}
          </Button>
        </form>
      </Card>

      {error && <Alert tone="error">{error}</Alert>}

      {result && (
        <Card className="p-6" aria-live="polite">
          <h2
            className={cn(
              "text-base font-semibold",
              result.status === "answered" ? "text-emerald-700" : "text-amber-700",
            )}
          >
            {result.status === "answered" ? t("answered") : t("handover")}
          </h2>
          {result.status === "answered" ? (
            <p className="mt-3 text-sm whitespace-pre-line text-slate-800">{result.answer}</p>
          ) : (
            result.reason && (
              <p className="mt-3 text-sm text-slate-700">{t(`reasons.${result.reason}`)}</p>
            )
          )}

          {result.sources.length > 0 && (
            <div className="mt-6">
              <h3 className="text-sm font-semibold text-slate-900">{t("sources")}</h3>
              <ol className="mt-2 space-y-2">
                {result.sources.map((source, index) => (
                  <li key={index} className="rounded-lg bg-slate-50 p-3 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-slate-900">
                        [{index + 1}] {source.title}
                        {source.page ? ` · ${t("page", { page: source.page })}` : ""}
                      </span>
                      <span className="text-xs text-slate-500">
                        {t("score")}: {percent(source.score)}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-3 text-slate-600">{source.snippet}</p>
                  </li>
                ))}
              </ol>
            </div>
          )}

          <p className="mt-4 text-xs text-slate-500">
            {result.top_score !== null && `${t("score")}: ${percent(result.top_score)} · `}
            {t("threshold", { value: percent(result.threshold) })}
            {result.model && ` · ${t("model", { model: result.model })}`}
          </p>
        </Card>
      )}
    </div>
  );
}

function SettingsCard() {
  const t = useTranslations("app.knowledge.settings");
  const errorMessage = useErrorMessage();
  const [settings, setSettings] = useState<AISettings | null>(null);
  const [threshold, setThreshold] = useState(0.5);
  const [model, setModel] = useState("");
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.get<AISettings>("/api/v1/knowledge/settings").then(
      (data) => {
        setSettings(data);
        setThreshold(data.retrieval_threshold);
        setModel(data.llm_model);
      },
      (err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }),
    );
  }, [errorMessage]);

  async function save(body: Record<string, unknown>) {
    setLoading(true);
    setNotice(null);
    try {
      const data = await api.patch<AISettings>("/api/v1/knowledge/settings", body);
      setSettings(data);
      setThreshold(data.retrieval_threshold);
      setModel(data.llm_model);
      setNotice({ tone: "success", text: t("saved") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setLoading(false);
    }
  }

  if (!settings) return null;

  return (
    <Card className="h-fit p-6">
      <h2 className="mb-4 text-base font-semibold text-slate-900">{t("title")}</h2>
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          void save({ retrieval_threshold: threshold, llm_model: model });
        }}
      >
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
        <div className="space-y-1.5">
          <label
            htmlFor="ai-threshold"
            className="flex justify-between text-sm font-medium text-slate-800"
          >
            {t("threshold")}
            <span className="tabular-nums">{threshold.toFixed(2)}</span>
          </label>
          <input
            id="ai-threshold"
            type="range"
            min={0.2}
            max={0.95}
            step={0.01}
            value={threshold}
            onChange={(e) => setThreshold(Number(e.target.value))}
            className="w-full accent-brand-600"
            aria-describedby="ai-threshold-hint"
          />
          <p id="ai-threshold-hint" className="text-xs text-slate-500">
            {t("thresholdHint", { value: settings.default_retrieval_threshold.toFixed(2) })}
          </p>
        </div>
        <SelectField
          label={t("model")}
          value={model}
          onChange={(e) => setModel(e.target.value)}
          options={settings.allowed_llm_models.map((m) => ({
            value: m,
            label: t.has(`models.${m}` as never) ? t(`models.${m}` as never) : m,
          }))}
        />
        <div className="flex flex-wrap gap-3">
          <Button type="submit" loading={loading}>
            {t("save")}
          </Button>
          <Button
            variant="ghost"
            onClick={() => void save({ retrieval_threshold: null, llm_model: null })}
          >
            {t("reset")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
