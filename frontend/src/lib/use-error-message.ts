"use client";

import { useCallback } from "react";
import { useTranslations } from "next-intl";

import { ApiError } from "./api/client";

/** Maps API error codes to translated, user-friendly messages (stable function identity). */
export function useErrorMessage(): (error: unknown) => string {
  const t = useTranslations("errors");
  return useCallback(
    (error: unknown) => {
      const code = error instanceof ApiError ? error.code : "unknown";
      return t.has(code as never) ? t(code as never) : t("unknown");
    },
    [t],
  );
}
