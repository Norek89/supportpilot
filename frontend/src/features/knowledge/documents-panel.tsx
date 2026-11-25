"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Upload } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { TextField } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { api, ApiError } from "@/lib/api/client";
import type { KnowledgeDocument } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

import { StatusBadge } from "./status-badge";

const MAX_BYTES = 20 * 1024 * 1024;
const POLL_MS = 3000;
const DOCUMENT_ERRORS = [
  "pdf_encrypted",
  "pdf_too_many_pages",
  "pdf_unreadable",
  "pdf_no_text",
  "embedding_unavailable",
  "storage_error",
] as const;

type Notice = { tone: "success" | "error"; text: string } | null;

function formatSize(bytes: number, format: ReturnType<typeof useFormatter>): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) {
    return `${format.number(bytes / 1024, { maximumFractionDigits: 0 })} KB`;
  }
  return `${format.number(bytes / 1024 / 1024, { maximumFractionDigits: 1 })} MB`;
}

export function DocumentsPanel() {
  const t = useTranslations("app.knowledge.documents");
  const confirm = useConfirm();
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const isAdmin = me.role === "company_admin";

  const [documents, setDocuments] = useState<KnowledgeDocument[] | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(
    () =>
      api.get<{ items: KnowledgeDocument[] }>("/api/v1/knowledge/documents").then(
        (data) => setDocuments(data.items),
        (err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }),
      ),
    [errorMessage],
  );

  useEffect(() => {
    void load();
  }, [load]);

  // Poll while documents are still being processed in the background.
  const inProgress = documents?.some((d) => d.status === "pending" || d.status === "processing");
  useEffect(() => {
    if (!inProgress) return;
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [inProgress, load]);

  async function reindex(doc: KnowledgeDocument) {
    setBusyId(doc.id);
    await api
      .post(`/api/v1/knowledge/documents/${doc.id}/reindex`)
      .catch((err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }));
    setBusyId(null);
    await load();
  }

  async function remove(doc: KnowledgeDocument) {
    if (!(await confirm({ title: t("confirmDelete", { title: doc.title }), danger: true }))) return;
    setBusyId(doc.id);
    try {
      await api.delete(`/api/v1/knowledge/documents/${doc.id}`);
      setNotice({ tone: "success", text: t("deleted") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    }
    setBusyId(null);
    await load();
  }

  function failureText(doc: KnowledgeDocument): string {
    const code = DOCUMENT_ERRORS.find((c) => c === doc.error_code);
    return t(`errors.${code ?? "unknown"}`);
  }

  return (
    <div className="space-y-6">
      {isAdmin && (
        <UploadForm
          onUploaded={async (doc) => {
            setNotice({ tone: "success", text: t("uploaded", { title: doc.title }) });
            await load();
          }}
          onError={(text) => setNotice({ tone: "error", text })}
        />
      )}

      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}

      <Card className="overflow-hidden">
        {documents === null ? (
          <div className="flex justify-center p-10">
            <Spinner className="size-6 text-brand-600" />
          </div>
        ) : documents.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">{t("empty")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold tracking-wide text-slate-600 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.title")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.status")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.size")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.chunks")}
                  </th>
                  {isAdmin && (
                    <th scope="col" className="px-4 py-3 text-right">
                      {t("columns.actions")}
                    </th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr key={doc.id}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{doc.title}</p>
                      <p className="text-slate-500">
                        {doc.original_filename}
                        {doc.page_count ? ` · ${t("pages", { count: doc.page_count })}` : ""}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={doc.status} />
                      {doc.status === "failed" && (
                        <p className="mt-1 text-xs text-red-700">{failureText(doc)}</p>
                      )}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-700">
                      {formatSize(doc.size_bytes, format)}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{doc.chunk_count}</td>
                    {isAdmin && (
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-2">
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={busyId === doc.id}
                            onClick={() => void reindex(doc)}
                          >
                            {t("reindex")}
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={busyId === doc.id}
                            onClick={() => void remove(doc)}
                          >
                            {t("delete")}
                          </Button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

function UploadForm({
  onUploaded,
  onError,
}: {
  onUploaded: (doc: KnowledgeDocument) => Promise<void>;
  onError: (text: string) => void;
}) {
  const t = useTranslations("app.knowledge.documents");
  const errorMessage = useErrorMessage();
  const fileInput = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [fileName, setFileName] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = fileInput.current?.files?.[0];
    if (!file) return;
    if (file.size > MAX_BYTES) {
      onError(errorMessage(new ApiError(413, "file_too_large", "")));
      return;
    }
    const form = new FormData();
    form.append("file", file);
    if (title.trim()) form.append("title", title.trim());
    setLoading(true);
    try {
      const doc = await api.upload<KnowledgeDocument>("/api/v1/knowledge/documents", form);
      setTitle("");
      if (fileInput.current) fileInput.current.value = "";
      setFileName(null);
      await onUploaded(doc);
    } catch (err) {
      onError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card className="p-6">
      <h2 className="text-base font-semibold text-slate-900">{t("upload")}</h2>
      <p className="mt-1 text-sm text-slate-600">{t("uploadHint")}</p>
      <form
        onSubmit={onSubmit}
        className="mt-4 grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
      >
        <div className="space-y-1.5">
          <span id="knowledge-file-label" className="block text-sm font-medium text-slate-800">
            {t("chooseFile")}
          </span>
          {/* Styled picker: the native control is visually hidden but stays focusable. */}
          <label
            htmlFor="knowledge-file"
            className="flex cursor-pointer items-center gap-3 rounded-lg bg-surface px-3 py-2.5 text-sm shadow-sm ring-1 ring-slate-200 ring-inset focus-within:ring-2 focus-within:ring-brand-600 hover:bg-slate-50"
          >
            <span className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-brand-50 px-2 py-1 text-xs font-medium text-brand-700">
              <Upload aria-hidden="true" className="size-3.5" />
              {t("browse")}
            </span>
            <span className={cn("truncate", fileName ? "text-slate-900" : "text-slate-500")}>
              {fileName ?? t("noFile")}
            </span>
            <input
              id="knowledge-file"
              ref={fileInput}
              type="file"
              required
              aria-labelledby="knowledge-file-label"
              accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
              onChange={(e) => setFileName(e.target.files?.[0]?.name ?? null)}
              className="sr-only"
            />
          </label>
        </div>
        <TextField
          label={t("titleLabel")}
          optional
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={300}
        />
        <Button type="submit" loading={loading}>
          {loading ? t("uploading") : t("upload")}
        </Button>
      </form>
    </Card>
  );
}
