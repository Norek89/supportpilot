"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SelectField, TextField } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { useSession } from "@/features/session/session-provider";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/client";
import type { User, UserRole } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useErrorMessage } from "@/lib/use-error-message";

type Status = "active" | "invited" | "inactive";

function statusOf(user: User): Status {
  if (!user.is_active) return "inactive";
  return user.is_email_verified ? "active" : "invited";
}

const STATUS_STYLE: Record<Status, string> = {
  active: "bg-emerald-50 text-emerald-700",
  invited: "bg-amber-50 text-amber-700",
  inactive: "bg-slate-100 text-slate-500",
};

export function TeamPage() {
  const t = useTranslations("app.team");
  const tr = useTranslations("app.roles");
  const errorMessage = useErrorMessage();
  const { me } = useSession();
  const router = useRouter();

  const [users, setUsers] = useState<User[] | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(
    () =>
      api.get<{ items: User[] }>("/api/v1/users").then(
        (data) => setUsers(data.items),
        (err: unknown) => setNotice({ tone: "error", text: errorMessage(err) }),
      ),
    [errorMessage],
  );

  const isAdmin = me.role === "company_admin";
  useEffect(() => {
    if (!isAdmin) router.replace("/dashboard");
    else void load();
  }, [isAdmin, load, router]);

  async function update(user: User, changes: Partial<Pick<User, "role" | "is_active">>) {
    setBusyId(user.id);
    setNotice(null);
    try {
      await api.patch(`/api/v1/users/${user.id}`, changes);
      setNotice({ tone: "success", text: t("updated") });
      await load();
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusyId(null);
    }
  }

  async function resend(user: User) {
    setBusyId(user.id);
    setNotice(null);
    try {
      await api.post(`/api/v1/users/${user.id}/resend-invitation`);
      setNotice({ tone: "success", text: t("invitationResent") });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <PageHeader
        title={t("title")}
        subtitle={t("subtitle")}
        actions={!inviteOpen && <Button onClick={() => setInviteOpen(true)}>{t("invite")}</Button>}
      />

      {notice && (
        <Alert tone={notice.tone} className="mb-6">
          {notice.text}
        </Alert>
      )}

      {inviteOpen && (
        <InviteForm
          onCancel={() => setInviteOpen(false)}
          onInvited={async (email) => {
            setInviteOpen(false);
            setNotice({ tone: "success", text: t("inviteSent", { email }) });
            await load();
          }}
        />
      )}

      <Card className="overflow-hidden">
        {users === null ? (
          <div className="flex justify-center p-10">
            <Spinner className="size-6 text-brand-600" />
          </div>
        ) : users.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">{t("empty")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold tracking-wide text-slate-600 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.name")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.role")}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t("columns.status")}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t("columns.actions")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((user) => {
                  const status = statusOf(user);
                  const isMe = user.id === me.id;
                  return (
                    <tr key={user.id}>
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">
                          {user.full_name ?? user.email}
                          {isMe && (
                            <span className="ml-2 text-xs text-slate-500">({t("you")})</span>
                          )}
                        </p>
                        {user.full_name && <p className="text-slate-500">{user.email}</p>}
                      </td>
                      <td className="px-4 py-3 text-slate-700">{tr(user.role)}</td>
                      <td className="px-4 py-3">
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-xs font-medium",
                            STATUS_STYLE[status],
                          )}
                        >
                          {t(`status.${status}`)}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap justify-end gap-2">
                          {status === "invited" && (
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={busyId === user.id}
                              onClick={() => void resend(user)}
                            >
                              {t("resendInvitation")}
                            </Button>
                          )}
                          {user.is_active && !isMe && (
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={busyId === user.id}
                              onClick={() =>
                                void update(user, {
                                  role:
                                    user.role === "company_admin" ? "operator" : "company_admin",
                                })
                              }
                            >
                              {user.role === "company_admin" ? t("makeOperator") : t("makeAdmin")}
                            </Button>
                          )}
                          {!isMe && (
                            <Button
                              size="sm"
                              variant={user.is_active ? "danger" : "secondary"}
                              disabled={busyId === user.id}
                              onClick={() => void update(user, { is_active: !user.is_active })}
                            >
                              {user.is_active ? t("deactivate") : t("activate")}
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function InviteForm({
  onCancel,
  onInvited,
}: {
  onCancel: () => void;
  onInvited: (email: string) => Promise<void>;
}) {
  const t = useTranslations("app.team");
  const tr = useTranslations("app.roles");
  const tc = useTranslations("common");
  const errorMessage = useErrorMessage();
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<UserRole>("operator");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.post("/api/v1/users", { email, full_name: fullName.trim() || null, role });
      await onInvited(email);
    } catch (err) {
      setError(err);
      setLoading(false);
    }
  }

  return (
    <Card className="mb-6 p-6">
      <h2 className="mb-4 text-base font-semibold text-slate-900">{t("inviteTitle")}</h2>
      <form onSubmit={onSubmit} className="space-y-4">
        {error !== null && <Alert tone="error">{errorMessage(error)}</Alert>}
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField
            label={t("email")}
            type="email"
            autoComplete="off"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <TextField
            label={t("fullName")}
            optional
            autoComplete="off"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            maxLength={200}
          />
          <SelectField
            label={t("role")}
            value={role}
            onChange={(e) => setRole(e.target.value as UserRole)}
            options={[
              { value: "operator", label: tr("operator") },
              { value: "company_admin", label: tr("company_admin") },
            ]}
          />
        </div>
        <div className="flex gap-3">
          <Button type="submit" loading={loading}>
            {t("sendInvite")}
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            {tc("cancel")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
