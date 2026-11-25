"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useTranslations } from "next-intl";

import { Button } from "./button";

interface ConfirmOptions {
  title: string;
  message?: string;
  confirmLabel?: string;
  /** Destructive actions get a red confirm button. */
  danger?: boolean;
}

type Confirm = (options: ConfirmOptions) => Promise<boolean>;

const ConfirmContext = createContext<Confirm | null>(null);

/** Accessible replacement for window.confirm (native <dialog>: focus trap, Escape, backdrop). */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const t = useTranslations("common");
  const ref = useRef<HTMLDialogElement>(null);
  const resolver = useRef<((value: boolean) => void) | null>(null);
  const [options, setOptions] = useState<ConfirmOptions | null>(null);
  const titleId = useId();
  const messageId = useId();

  const confirm = useCallback<Confirm>((next) => {
    setOptions(next);
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  useEffect(() => {
    if (options && ref.current && !ref.current.open) ref.current.showModal();
  }, [options]);

  function close(result: boolean) {
    ref.current?.close();
    resolver.current?.(result);
    resolver.current = null;
    setOptions(null);
  }

  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <dialog
        ref={ref}
        aria-labelledby={titleId}
        aria-describedby={options?.message ? messageId : undefined}
        onCancel={(event) => {
          event.preventDefault();
          close(false);
        }}
        className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl bg-surface p-0 text-slate-900 shadow-2xl ring-1 ring-slate-200 backdrop:bg-slate-950/40 backdrop:backdrop-blur-[2px]"
      >
        {options && (
          <div className="p-6">
            <h2 id={titleId} className="text-base font-semibold">
              {options.title}
            </h2>
            {options.message && (
              <p id={messageId} className="mt-2 text-sm text-slate-600">
                {options.message}
              </p>
            )}
            <div className="mt-6 flex justify-end gap-2">
              <Button variant="secondary" onClick={() => close(false)}>
                {t("cancel")}
              </Button>
              <Button
                variant={options.danger ? "dangerSolid" : "primary"}
                onClick={() => close(true)}
                autoFocus
              >
                {options.confirmLabel ?? t("confirm")}
              </Button>
            </div>
          </div>
        )}
      </dialog>
    </ConfirmContext.Provider>
  );
}

export function useConfirm(): Confirm {
  const confirm = useContext(ConfirmContext);
  if (!confirm) throw new Error("useConfirm must be used inside ConfirmProvider");
  return confirm;
}
