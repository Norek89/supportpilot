"use client";

import { useTranslations } from "next-intl";

import { Spinner } from "@/components/ui/spinner";
import type { IndexStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";

const STYLE: Record<IndexStatus, string> = {
  pending: "bg-slate-100 text-slate-600",
  processing: "bg-brand-50 text-brand-700",
  ready: "bg-emerald-50 text-emerald-700",
  failed: "bg-red-50 text-red-700",
};

export function StatusBadge({ status }: { status: IndexStatus }) {
  const t = useTranslations("app.knowledge.documents.status");
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
        STYLE[status],
      )}
    >
      {(status === "pending" || status === "processing") && <Spinner className="size-3" />}
      {t(status)}
    </span>
  );
}
