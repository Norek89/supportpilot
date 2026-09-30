"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { PageHeader } from "@/components/page-header";
import { cn } from "@/lib/cn";

import { DocumentsPanel } from "./documents-panel";
import { FaqPanel } from "./faq-panel";
import { TestPanel } from "./test-panel";

const TABS = ["documents", "faq", "test"] as const;
type Tab = (typeof TABS)[number];

export function KnowledgePage() {
  const t = useTranslations("app.knowledge");
  const [tab, setTab] = useState<Tab>("documents");

  return (
    <>
      <PageHeader title={t("title")} subtitle={t("subtitle")} />
      <div
        role="tablist"
        aria-label={t("title")}
        className="mb-6 flex gap-1 border-b border-slate-200"
      >
        {TABS.map((key) => (
          <button
            key={key}
            role="tab"
            id={`tab-${key}`}
            aria-controls={`panel-${key}`}
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={cn(
              "-mb-px border-b-2 px-4 py-2.5 text-sm font-medium",
              tab === key
                ? "border-brand-600 text-brand-700"
                : "border-transparent text-slate-600 hover:text-slate-900",
            )}
          >
            {t(`tabs.${key}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "documents" && <DocumentsPanel />}
        {tab === "faq" && <FaqPanel />}
        {tab === "test" && <TestPanel />}
      </div>
    </>
  );
}
