/** Minimal client for the public widget API. No cookies are ever sent (credentials: "omit"). */

export interface WidgetConfig {
  title: string;
  greeting: string;
  color: string;
  position: "right" | "left";
  privacy_url: string | null;
  locale: string;
}

export interface ChatMessage {
  id: string;
  sender: "visitor" | "bot" | "operator" | "system";
  content: string;
  created_at: string | null;
  handover: boolean;
  sources: { title: string; page: number | null }[];
}

export interface Session {
  conversationId: string;
  token: string;
}

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`HTTP ${status}`);
  }
}

export class WidgetApi {
  constructor(
    private readonly base: string,
    private readonly key: string,
  ) {}

  private async request<T>(path: string, init: RequestInit = {}, session?: Session): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (init.body) headers["Content-Type"] = "application/json";
    if (session) headers.Authorization = `Bearer ${session.token}`;
    const response = await fetch(`${this.base}/api/v1/widget${path}`, {
      ...init,
      headers,
      credentials: "omit",
      mode: "cors",
    });
    if (!response.ok) throw new ApiError(response.status);
    return (await response.json()) as T;
  }

  config(): Promise<WidgetConfig> {
    return this.request(`/config?key=${encodeURIComponent(this.key)}`);
  }

  async start(locale: string): Promise<Session> {
    const data = await this.request<{ conversation_id: string; token: string }>("/conversations", {
      method: "POST",
      body: JSON.stringify({ key: this.key, locale }),
    });
    return { conversationId: data.conversation_id, token: data.token };
  }

  async history(session: Session): Promise<ChatMessage[]> {
    const data = await this.request<{ items: ChatMessage[] }>(
      `/conversations/${session.conversationId}/messages`,
      {},
      session,
    );
    return data.items;
  }

  async send(session: Session, content: string): Promise<ChatMessage[]> {
    const data = await this.request<{ items: ChatMessage[] }>(
      `/conversations/${session.conversationId}/messages`,
      { method: "POST", body: JSON.stringify({ content }) },
      session,
    );
    return data.items;
  }

  async requestHuman(session: Session): Promise<ChatMessage[]> {
    const data = await this.request<{ items: ChatMessage[] }>(
      `/conversations/${session.conversationId}/handover`,
      { method: "POST" },
      session,
    );
    return data.items;
  }

  /**
   * Server-Sent Events via fetch (EventSource cannot send an Authorization header, and the
   * token must not appear in URLs). Resolves when the stream ends; the caller reconnects.
   */
  async listen(
    session: Session,
    onMessage: (message: ChatMessage) => void,
    signal: AbortSignal,
  ): Promise<void> {
    const response = await fetch(
      `${this.base}/api/v1/widget/conversations/${session.conversationId}/events`,
      {
        headers: { Accept: "text/event-stream", Authorization: `Bearer ${session.token}` },
        credentials: "omit",
        mode: "cors",
        signal,
      },
    );
    if (!response.ok || !response.body) throw new ApiError(response.status);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      let boundary: number;
      while ((boundary = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const lines = block.split("\n");
        const type = lines.find((line) => line.startsWith("event: "))?.slice(7) ?? "message";
        const data = lines
          .filter((line) => line.startsWith("data: "))
          .map((line) => line.slice(6))
          .join("\n");
        if (!data || type !== "message") continue;
        try {
          onMessage(JSON.parse(data) as ChatMessage);
        } catch {
          // ignore malformed events
        }
      }
    }
  }
}
