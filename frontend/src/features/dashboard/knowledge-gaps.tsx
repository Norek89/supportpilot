"use client";

import { useState, type FormEvent } from "react";
import { useFormatter, useNow, useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextAreaField, TextField } from "@/components/ui/field";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { KnowledgeGap } from "@/lib/api/types";
import { useErrorMessage } from "@/lib/use-error-message";

type Notice = { tone: "success" | "error"; text: string } | null;

/**
 * Questions the assistant could not answer, most frequent first. Admins close a gap by adding
 * an FAQ entry for it (or by marking it as done, e.g. after uploading a document).
 */
export function KnowledgeGaps({
  items,
  total,
  isAdmin,
  onChange,
}: {
  items: KnowledgeGap[];
  total: number;
  isAdmin: boolean;
  onChange: () => Promise<void>;
}) {
  const t = useTranslations("app.dashboard.gaps");
  const tInbox = useTranslations("app.inbox");
  const reasonLabel = (reason: string) =>
    tInbox.has(`reasons.${reason}` as never) ? tInbox(`reasons.${reason}` as never) : reason;
  const format = useFormatter();
  // Re-renders every minute so relative times ("vor 2 Min.") stay current.
  const now = useNow({ updateInterval: 60_000 });
  const errorMessage = useErrorMessage();
  const [answering, setAnswering] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);

  async function resolve(gap: KnowledgeGap, answer?: { question: string; answer: string }) {
    setBusy(gap.id);
    setNotice(null);
    try {
      if (answer) await api.post("/api/v1/knowledge/faq", answer);
      await api.post(`/api/v1/dashboard/knowledge-gaps/${gap.id}/resolve`);
      setAnswering(null);
      setNotice({ tone: "success", text: answer ? t("faqCreated") : t("resolved") });
      await onChange();
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      {items.length === 0 ? (
        <p className="text-sm text-slate-500">{t("empty")}</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {items.map((gap) => (
            <li key={gap.id} className="py-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium break-words text-slate-900">{gap.question}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {t("asked", { count: gap.occurrences })} ·{" "}
                    {t("lastAsked", {
                      when: format.relativeTime(new Date(gap.last_asked_at), now),
                    })}{" "}
                    · {reasonLabel(gap.reason)}
                  </p>
                </div>
                {isAdmin && answering !== gap.id && (
                  <div className="flex shrink-0 gap-2">
                    <Button size="sm" onClick={() => setAnswering(gap.id)}>
                      {t("answer")}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={busy === gap.id}
                      onClick={() => void resolve(gap)}
                    >
                      {t("markDone")}
                    </Button>
                  </div>
                )}
              </div>
              {answering === gap.id && (
                <AnswerForm
                  gap={gap}
                  busy={busy === gap.id}
                  onCancel={() => setAnswering(null)}
                  onSave={(question, answer) => void resolve(gap, { question, answer })}
                />
              )}
            </li>
          ))}
        </ul>
      )}
      {total > items.length && (
        <p className="text-xs text-slate-500">{t("more", { count: total - items.length })}</p>
      )}
      {isAdmin && (
        <p className="text-xs text-slate-500">
          {t.rich("hint", {
            link: (chunks) => (
              <Link href="/knowledge" className="font-medium text-brand-700 hover:underline">
                {chunks}
              </Link>
            ),
          })}
        </p>
      )}
    </div>
  );
}

function AnswerForm({
  gap,
  busy,
  onCancel,
  onSave,
}: {
  gap: KnowledgeGap;
  busy: boolean;
  onCancel: () => void;
  onSave: (question: string, answer: string) => void;
}) {
  const t = useTranslations("app.dashboard.gaps");
  const [question, setQuestion] = useState(gap.question.slice(0, 500));
  const [answer, setAnswer] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (question.trim() && answer.trim()) onSave(question.trim(), answer.trim());
  }

  return (
    <form onSubmit={submit} className="mt-3 space-y-3 rounded-lg bg-slate-50 p-4">
      <TextField
        label={t("faqQuestion")}
        value={question}
        maxLength={500}
        required
        onChange={(e) => setQuestion(e.target.value)}
      />
      <TextAreaField
        label={t("faqAnswer")}
        hint={t("faqAnswerHint")}
        value={answer}
        rows={4}
        maxLength={5000}
        required
        autoFocus
        onChange={(e) => setAnswer(e.target.value)}
      />
      <div className="flex gap-2">
        <Button type="submit" size="sm" loading={busy}>
          {t("saveFaq")}
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}
