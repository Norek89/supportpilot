"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { TextAreaField, TextField } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { api } from "@/lib/api/client";
import type { FaqItem } from "@/lib/api/types";
import { useErrorMessage } from "@/lib/use-error-message";

import { StatusBadge } from "./status-badge";

type Notice = { tone: "success" | "error"; text: string } | null;

export function FaqPanel() {
  const t = useTranslations("app.knowledge.faq");
  const confirm = useConfirm();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const isAdmin = me.role === "company_admin";

  const [items, setItems] = useState<FaqItem[] | null>(null);
  const [editing, setEditing] = useState<string | "new" | null>(null);
  const [notice, setNotice] = useState<Notice>(null);

  const load = useCallback(
    () =>
      api.get<{ items: FaqItem[] }>("/api/v1/knowledge/faq").then(
        (data) => setItems(data.items),
        (err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }),
      ),
    [errorMessage],
  );

  useEffect(() => {
    void load();
  }, [load]);

  // New or changed entries are indexed in the background; refresh until they are ready.
  const inProgress = items?.some((i) => i.status === "pending" || i.status === "processing");
  useEffect(() => {
    if (!inProgress) return;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [inProgress, load]);

  async function run(action: () => Promise<unknown>, success?: string) {
    setNotice(null);
    try {
      await action();
      if (success) setNotice({ tone: "success", text: success });
      setEditing(null);
      await load();
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    }
  }

  return (
    <div className="space-y-6">
      {isAdmin && editing !== "new" && (
        <div>
          <Button onClick={() => setEditing("new")}>{t("add")}</Button>
        </div>
      )}
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      {editing === "new" && (
        <FaqForm
          onCancel={() => setEditing(null)}
          onSave={(question, answer) =>
            run(() => api.post("/api/v1/knowledge/faq", { question, answer }), t("saved"))
          }
        />
      )}

      {items === null ? (
        <div className="flex justify-center p-10">
          <Spinner className="size-6 text-brand-600" />
        </div>
      ) : items.length === 0 ? (
        <Card className="p-6">
          <p className="text-sm text-slate-500">{t("empty")}</p>
        </Card>
      ) : (
        <ul className="space-y-3">
          {items.map((item) =>
            editing === item.id ? (
              <li key={item.id}>
                <FaqForm
                  initial={item}
                  onCancel={() => setEditing(null)}
                  onSave={(question, answer) =>
                    run(
                      () => api.patch(`/api/v1/knowledge/faq/${item.id}`, { question, answer }),
                      t("saved"),
                    )
                  }
                />
              </li>
            ) : (
              <li key={item.id}>
                <Card className="p-5">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0 space-y-1">
                      <p className="font-medium text-slate-900">{item.question}</p>
                      <p className="text-sm whitespace-pre-line text-slate-700">{item.answer}</p>
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <StatusBadge status={item.status} />
                        {!item.is_active && (
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-500">
                            {t("inactive")}
                          </span>
                        )}
                      </div>
                    </div>
                    {isAdmin && (
                      <div className="flex shrink-0 flex-wrap gap-2">
                        <Button size="sm" variant="secondary" onClick={() => setEditing(item.id)}>
                          {t("edit")}
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() =>
                            void run(() =>
                              api.patch(`/api/v1/knowledge/faq/${item.id}`, {
                                is_active: !item.is_active,
                              }),
                            )
                          }
                        >
                          {item.is_active ? t("deactivate") : t("activate")}
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => {
                            void confirm({ title: t("confirmDelete"), danger: true }).then((ok) => {
                              if (!ok) return;
                              void run(() => api.delete(`/api/v1/knowledge/faq/${item.id}`));
                            });
                          }}
                        >
                          {t("delete")}
                        </Button>
                      </div>
                    )}
                  </div>
                </Card>
              </li>
            ),
          )}
        </ul>
      )}
    </div>
  );
}

function FaqForm({
  initial,
  onSave,
  onCancel,
}: {
  initial?: FaqItem;
  onSave: (question: string, answer: string) => Promise<void>;
  onCancel: () => void;
}) {
  const t = useTranslations("app.knowledge.faq");
  const tc = useTranslations("common");
  const [question, setQuestion] = useState(initial?.question ?? "");
  const [answer, setAnswer] = useState(initial?.answer ?? "");
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    await onSave(question.trim(), answer.trim());
    setLoading(false);
  }

  return (
    <Card className="p-5">
      <form onSubmit={onSubmit} className="space-y-4">
        <TextField
          label={t("question")}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          minLength={3}
          maxLength={500}
        />
        <TextAreaField
          label={t("answer")}
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          required
          maxLength={5000}
          rows={4}
        />
        <div className="flex gap-3">
          <Button type="submit" loading={loading}>
            {t("save")}
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            {tc("cancel")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
