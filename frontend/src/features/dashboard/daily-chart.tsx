"use client";

import { useState } from "react";
import { useFormatter, useTranslations } from "next-intl";

import type { DailyPoint } from "@/lib/api/types";
import { cn } from "@/lib/cn";

// Validated pair (dataviz validator, light surface): brand blue = automated, amber = handed over.
// Amber is below 3:1 against white, so a legend and a table view are always available.
const AUTOMATED = "bg-brand-600";
const HANDED_OVER = "bg-amber-500";

function niceMax(value: number): number {
  if (value <= 4) return 4;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * magnitude * 4 >= value) ?? 10;
  return step * magnitude * 4;
}

/** Stacked daily bars: conversations solved by the assistant and those handed to the team. */
export function DailyChart({ points }: { points: DailyPoint[] }) {
  const t = useTranslations("app.dashboard.chart");
  const format = useFormatter();
  const [active, setActive] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);

  const max = niceMax(Math.max(0, ...points.map((p) => p.conversations)));
  const labelEvery = points.length > 31 ? 14 : points.length > 7 ? 5 : 1;
  const day = (iso: string, long = false) => {
    const date = new Date(`${iso}T12:00:00`);
    return long
      ? format.dateTime(date, { weekday: "short", day: "numeric", month: "short" })
      : format.dateTime(date, { day: "numeric", month: "numeric" });
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <ul className="flex flex-wrap gap-4 text-xs text-slate-600" aria-label={t("legend")}>
          <li className="flex items-center gap-1.5">
            <span className={cn("size-2.5 rounded-sm", AUTOMATED)} aria-hidden="true" />
            {t("automated")}
          </li>
          <li className="flex items-center gap-1.5">
            <span className={cn("size-2.5 rounded-sm", HANDED_OVER)} aria-hidden="true" />
            {t("handedOver")}
          </li>
        </ul>
        <button
          type="button"
          onClick={() => setAsTable((v) => !v)}
          className="text-xs font-medium text-brand-700 hover:underline"
          aria-pressed={asTable}
        >
          {asTable ? t("showChart") : t("showTable")}
        </button>
      </div>

      {asTable ? (
        <div className="max-h-72 overflow-y-auto">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 bg-surface text-xs text-slate-500">
              <tr>
                <th className="py-2 font-medium">{t("day")}</th>
                <th className="py-2 text-right font-medium">{t("conversations")}</th>
                <th className="py-2 text-right font-medium">{t("automated")}</th>
                <th className="py-2 text-right font-medium">{t("handedOver")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-800">
              {points.map((p) => (
                <tr key={p.day}>
                  <td className="py-1.5">{day(p.day, true)}</td>
                  <td className="py-1.5 text-right tabular-nums">{p.conversations}</td>
                  <td className="py-1.5 text-right tabular-nums">
                    {p.conversations - p.handed_over}
                  </td>
                  <td className="py-1.5 text-right tabular-nums">{p.handed_over}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="relative pl-8" role="img" aria-label={t("ariaLabel")}>
          {/* Recessive grid: zero, half and max. */}
          <div
            className="pointer-events-none absolute inset-y-0 right-0 left-8 h-48"
            aria-hidden="true"
          >
            {[1, 0.5, 0].map((f) => (
              <div
                key={f}
                className="absolute inset-x-0 border-t border-slate-100"
                style={{ top: `${(1 - f) * 100}%` }}
              >
                <span className="absolute -top-2 -left-8 w-6 text-right text-[10px] text-slate-400 tabular-nums">
                  {max * f}
                </span>
              </div>
            ))}
          </div>
          <div className="relative flex h-48 items-end gap-0.5">
            {points.map((p, i) => {
              const automated = p.conversations - p.handed_over;
              return (
                <div
                  key={p.day}
                  className="group relative flex h-full flex-1 flex-col justify-end"
                  onMouseEnter={() => setActive(i)}
                  onMouseLeave={() => setActive(null)}
                >
                  {p.handed_over > 0 && (
                    <div
                      className={cn("mx-auto w-full max-w-6 rounded-t-[4px]", HANDED_OVER)}
                      style={{ height: `${(p.handed_over / max) * 100}%` }}
                    />
                  )}
                  {automated > 0 && (
                    <div
                      className={cn(
                        "mx-auto w-full max-w-6",
                        AUTOMATED,
                        p.handed_over > 0 ? "mt-0.5" : "rounded-t-[4px]",
                      )}
                      style={{ height: `${(automated / max) * 100}%` }}
                    />
                  )}
                  {active === i && (
                    <div
                      className={cn(
                        "pointer-events-none absolute bottom-full z-10 mb-2 w-max rounded-lg bg-slate-900 px-3 py-2 text-xs text-slate-50 shadow-lg",
                        i > points.length / 2 ? "right-0" : "left-0",
                      )}
                    >
                      <p className="font-medium">{day(p.day, true)}</p>
                      <p>{t("tooltipTotal", { count: p.conversations })}</p>
                      <p className="text-slate-300">
                        {t("automated")}: {automated} · {t("handedOver")}: {p.handed_over}
                      </p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <div className="mt-1 flex gap-0.5 text-[10px] text-slate-500" aria-hidden="true">
            {points.map((p, i) => (
              <span key={p.day} className="flex-1 text-center whitespace-nowrap">
                {(points.length - 1 - i) % labelEvery === 0 ? day(p.day) : ""}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
