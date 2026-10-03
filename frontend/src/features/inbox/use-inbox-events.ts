"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api/client";

export type InboxEvent =
  | { type: "message"; data: { conversation_id: string; message: unknown } }
  | { type: "conversation"; data: { id: string; status: string } }
  | { type: "ticket"; data: { id: string; status: string } };

const EVENT_TYPES = ["message", "conversation", "ticket"] as const;

/**
 * Live inbox events via Server-Sent Events (same origin, session cookie).
 * The server ends each stream after a few minutes and the access token is short-lived, so on
 * every error the session is refreshed (any API call does that) before reconnecting.
 */
export function useInboxEvents(onEvent: (event: InboxEvent) => void): boolean {
  const handler = useRef(onEvent);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    handler.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    let source: EventSource | null = null;
    let timer: number | undefined;
    let stopped = false;

    const connect = () => {
      if (stopped) return;
      source = new EventSource("/api/v1/inbox/stream");
      source.onopen = () => setConnected(true);
      for (const type of EVENT_TYPES) {
        source.addEventListener(type, (event) => {
          try {
            handler.current({ type, data: JSON.parse((event as MessageEvent).data) } as InboxEvent);
          } catch {
            // ignore malformed events
          }
        });
      }
      source.onerror = () => {
        setConnected(false);
        source?.close();
        // Refresh the session if needed, then reconnect.
        void api
          .get("/api/v1/inbox/summary")
          .catch(() => undefined)
          .finally(() => {
            timer = window.setTimeout(connect, 2000);
          });
      };
    };

    connect();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      source?.close();
    };
  }, []);

  return connected;
}
