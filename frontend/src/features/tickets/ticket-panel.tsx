"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useFormatter, useTranslations } from "next-intl";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { SelectField, TextAreaField } from "@/components/ui/field";
import { api } from "@/lib/api/client";
import type { Ticket, TicketStatus } from "@/lib/api/types";
import { useErrorMessage } from "@/lib/use-error-message";

interface Agent {
  id: string;
  name: string;
}

let agentsCache: Promise<Agent[]> | null = null;
function loadAgents(): Promise<Agent[]> {
  agentsCache ??= api
    .get<{ items: Agent[] }>("/api/v1/inbox/agents")
    .then((d) => d.items)
    .catch((err: unknown) => {
      agentsCache = null;
      throw err;
    });
  return agentsCache;
}

export function TicketPanel({
  ticket,
  onChange,
}: {
  ticket: Ticket;
  onChange: (ticket: Ticket) => void;
}) {
  const t = useTranslations("app.tickets");
  const format = useFormatter();
  const errorMessage = useErrorMessage();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    loadAgents().then(setAgents, () => undefined);
  }, []);

  async function update(body: Record<string, unknown>) {
    setError(null);
    try {
      onChange(await api.patch<Ticket>(`/api/v1/tickets/${ticket.id}`, body));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function addNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!note.trim()) return;
    setSaving(true);
    setError(null);
    try {
      onChange(await api.post<Ticket>(`/api/v1/tickets/${ticket.id}/notes`, { content: note }));
      setNote("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section aria-label={`${t("ticket")} #${ticket.number}`} className="space-y-4">
      <div>
        <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
          {t("ticket")} #{ticket.number}
        </p>
        <p className="mt-0.5 text-sm font-medium text-slate-900">{ticket.subject}</p>
        <p className="text-xs text-slate-500">
          {t("created")}:{" "}
          {format.dateTime(new Date(ticket.created_at), { dateStyle: "short", timeStyle: "short" })}
        </p>
      </div>
      {error && <Alert tone="error">{error}</Alert>}
      <SelectField
        label={t("status")}
        value={ticket.status}
        onChange={(e) => void update({ status: e.target.value as TicketStatus })}
        options={(["open", "pending", "resolved"] as const).map((s) => ({
          value: s,
          label: t(`statuses.${s}`),
        }))}
      />
      <SelectField
        label={t("assignee")}
        value={ticket.assignee_id ?? ""}
        onChange={(e) => void update({ assignee_id: e.target.value || null })}
        options={[
          { value: "", label: "—" },
          ...agents.map((a) => ({ value: a.id, label: a.name })),
        ]}
      />
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{t("notes")}</h3>
        <p className="text-xs text-slate-500">{t("notesHint")}</p>
        <ul className="mt-2 space-y-2">
          {ticket.notes.length === 0 && <li className="text-sm text-slate-500">{t("noNotes")}</li>}
          {ticket.notes.map((n) => (
            <li key={n.id} className="rounded-lg bg-amber-50 p-3 text-sm text-slate-800">
              <p className="whitespace-pre-line">{n.content}</p>
              <p className="mt-1 text-xs text-slate-500">
                {n.author_name ?? "—"} ·{" "}
                {format.dateTime(new Date(n.created_at), {
                  dateStyle: "short",
                  timeStyle: "short",
                })}
              </p>
            </li>
          ))}
        </ul>
        <form onSubmit={addNote} className="mt-3 space-y-2">
          <TextAreaField
            label={t("addNote")}
            placeholder={t("notePlaceholder")}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={2}
            maxLength={5000}
          />
          <Button type="submit" size="sm" variant="secondary" loading={saving}>
            {t("addNote")}
          </Button>
        </form>
      </div>
    </section>
  );
}
