/*
 * SupportPilot chat widget.
 * Embed: <script src="https://APP/widget/v1.js" data-key="wk_..." defer></script>
 *
 * Privacy by design: nothing is stored and no conversation is created until the visitor sends
 * the first message. The conversation token lives in sessionStorage (ends with the tab) –
 * no cookies, no tracking, no third-party requests.
 * Security: all content is rendered with textContent, never as HTML.
 */
import { ApiError, type ChatMessage, type Session, type WidgetConfig, WidgetApi } from "./api";
import { type Locale, pickLocale, texts, type Texts } from "./i18n";
import { onColor, STYLES } from "./styles";

const HOST_ID = "supportpilot-widget";
const HEX = /^#[0-9a-fA-F]{6}$/;
const CHAT_ICON =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" stroke-linejoin="round"/></svg>';
const CLOSE_ICON =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke-linecap="round"/></svg>';

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

class ChatWidget {
  private session: Session | null = null;
  private readonly seen = new Set<string>();
  private listening: AbortController | null = null;
  private opened = false;
  private busy = false;

  private readonly launcher = el("button", "launcher");
  private readonly panel = el("section", "panel");
  private readonly log = el("div", "log");
  private readonly errorBox = el("div", "error");
  private readonly input = el("textarea");
  private readonly sendButton = el("button", "send");
  private readonly typing: HTMLElement;

  constructor(
    private readonly api: WidgetApi,
    private readonly config: WidgetConfig,
    private readonly locale: Locale,
    private readonly t: Texts,
    private readonly storageKey: string,
  ) {
    // Animated dots; the text is announced to screen readers only.
    this.typing = el("div", "typing");
    this.typing.setAttribute("role", "status");
    this.typing.append(el("span", "dot"), el("span", "dot"), el("span", "dot"));
    this.typing.append(el("span", "sr-only", t.typing));
  }

  mount(): void {
    const host = el("div");
    host.id = HOST_ID;
    const root = host.attachShadow({ mode: "open" });
    const color = HEX.test(this.config.color) ? this.config.color : "#2553e6";
    host.style.setProperty("--sp-color", color);
    host.style.setProperty("--sp-on-color", onColor(color));

    const style = el("style");
    style.textContent = STYLES;

    const side = this.config.position === "left" ? "left" : "right";
    this.launcher.classList.add(side);
    this.launcher.type = "button";
    this.launcher.innerHTML = CHAT_ICON; // static, trusted markup
    this.launcher.setAttribute("aria-label", this.t.open);
    this.launcher.setAttribute("aria-expanded", "false");
    this.launcher.setAttribute("aria-controls", "sp-panel");
    this.launcher.addEventListener("click", () => this.toggle());

    this.panel.id = "sp-panel";
    this.panel.classList.add(side);
    this.panel.hidden = true;
    this.panel.setAttribute("role", "dialog");
    this.panel.setAttribute("aria-label", this.config.title);
    this.panel.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this.toggle(false);
    });

    const header = el("div", "header");
    header.append(el("h2", undefined, this.config.title));
    const close = el("button", "icon-button");
    close.type = "button";
    close.innerHTML = CLOSE_ICON; // static, trusted markup
    close.setAttribute("aria-label", this.t.close);
    close.addEventListener("click", () => this.toggle(false));
    header.append(close);

    this.log.setAttribute("role", "log");
    this.log.setAttribute("aria-live", "polite");
    this.addBubble({ sender: "bot", content: this.config.greeting, sources: [] });

    this.errorBox.hidden = true;
    this.errorBox.setAttribute("role", "alert");

    const footer = el("div", "footer");
    const composer = el("form", "composer");
    const label = el("label", "sr-only", this.t.input);
    label.htmlFor = "sp-input";
    this.input.id = "sp-input";
    this.input.rows = 1;
    this.input.maxLength = 2000;
    this.input.placeholder = this.t.placeholder;
    this.input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        void this.send();
      }
    });
    this.sendButton.type = "submit";
    this.sendButton.textContent = this.t.send;
    composer.addEventListener("submit", (e) => {
      e.preventDefault();
      void this.send();
    });
    composer.append(label, this.input, this.sendButton);

    const meta = el("div", "meta");
    const notice = el("span", undefined, this.t.aiNotice);
    const links = el("span");
    const human = el("button", "link", this.t.human);
    human.type = "button";
    human.addEventListener("click", () => void this.requestHuman());
    links.append(human);
    if (this.config.privacy_url && this.config.privacy_url.startsWith("https://")) {
      const privacy = el("a", "link", this.t.privacy);
      privacy.href = this.config.privacy_url;
      privacy.target = "_blank";
      privacy.rel = "noopener noreferrer";
      links.append(document.createTextNode(" · "), privacy);
    }
    meta.append(notice, links);
    footer.append(composer, meta);

    this.panel.append(header, this.log, this.errorBox, footer);
    root.append(style, this.launcher, this.panel);
    document.body.append(host);
  }

  private toggle(force?: boolean): void {
    this.opened = force ?? !this.opened;
    this.panel.hidden = !this.opened;
    this.launcher.setAttribute("aria-expanded", String(this.opened));
    this.launcher.setAttribute("aria-label", this.opened ? this.t.close : this.t.open);
    if (this.opened) {
      this.input.focus();
      void this.restore();
    } else {
      this.launcher.focus();
    }
  }

  // --- session --------------------------------------------------------------------------

  private readSession(): Session | null {
    try {
      const raw = sessionStorage.getItem(this.storageKey);
      return raw ? (JSON.parse(raw) as Session) : null;
    } catch {
      return null; // storage blocked: the chat still works for this page view
    }
  }

  private writeSession(session: Session | null): void {
    try {
      if (session) sessionStorage.setItem(this.storageKey, JSON.stringify(session));
      else sessionStorage.removeItem(this.storageKey);
    } catch {
      /* ignore */
    }
  }

  private async restore(): Promise<void> {
    if (this.session) return;
    const stored = this.readSession();
    if (!stored) return;
    try {
      const history = await this.api.history(stored);
      this.session = stored;
      history.forEach((m) => this.render(m));
      this.listen();
    } catch {
      this.writeSession(null); // expired or widget reset
    }
  }

  private resetSession(): void {
    this.listening?.abort();
    this.listening = null;
    this.session = null;
    this.writeSession(null);
  }

  private async ensureSession(): Promise<Session> {
    if (this.session) return this.session;
    this.session = await this.api.start(this.locale);
    this.writeSession(this.session);
    this.listen();
    return this.session;
  }

  // --- messaging ------------------------------------------------------------------------

  private async send(): Promise<void> {
    const content = this.input.value.trim();
    if (!content || this.busy) return;
    this.setBusy(true);
    try {
      let messages: ChatMessage[];
      try {
        messages = await this.api.send(await this.ensureSession(), content);
      } catch (error) {
        // The team closed the conversation: continue seamlessly in a new one.
        if (!(error instanceof ApiError && error.status === 409)) throw error;
        this.resetSession();
        messages = await this.api.send(await this.ensureSession(), content);
      }
      this.input.value = "";
      messages.forEach((m) => this.render(m));
    } catch (error) {
      this.showError(error);
    } finally {
      this.setBusy(false);
      this.input.focus();
    }
  }

  private async requestHuman(): Promise<void> {
    if (this.busy) return;
    this.setBusy(true, false);
    try {
      const session = await this.ensureSession();
      (await this.api.requestHuman(session)).forEach((m) => this.render(m));
    } catch (error) {
      this.showError(error);
    } finally {
      this.setBusy(false, false);
    }
  }

  private setBusy(busy: boolean, showTyping = true): void {
    this.busy = busy;
    this.sendButton.disabled = busy;
    this.errorBox.hidden = true;
    if (busy && showTyping) this.log.append(this.typing);
    else this.typing.remove();
    this.scroll();
  }

  private showError(error: unknown): void {
    const status = error instanceof ApiError ? error.status : 0;
    this.errorBox.textContent =
      status === 429
        ? this.t.rateLimited
        : status === 403 || status === 404
          ? this.t.unavailable
          : this.t.error;
    this.errorBox.hidden = false;
  }

  private render(message: ChatMessage): void {
    if (this.seen.has(message.id)) return; // SSE and HTTP responses may both deliver it
    this.seen.add(message.id);
    this.addBubble(message);
  }

  private addBubble(message: Pick<ChatMessage, "sender" | "content" | "sources">): void {
    const bubble = el("div", `msg ${message.sender}`);
    if (message.sender !== "system") {
      const who =
        message.sender === "visitor"
          ? this.t.you
          : message.sender === "operator"
            ? this.t.team
            : this.t.assistant;
      bubble.append(el("span", "sender", who));
    }
    bubble.append(document.createTextNode(message.content));
    if (message.sources.length > 0) {
      const list = message.sources
        .map((s) => (s.page ? `${s.title} (${this.t.page} ${s.page})` : s.title))
        .join(", ");
      bubble.append(el("span", "sources", `${this.t.sources}: ${list}`));
    }
    this.log.insertBefore(bubble, this.typing.parentNode === this.log ? this.typing : null);
    this.scroll();
  }

  private scroll(): void {
    this.log.scrollTop = this.log.scrollHeight;
  }

  // --- live updates ---------------------------------------------------------------------

  private listen(): void {
    if (this.listening || !this.session) return;
    const controller = new AbortController();
    this.listening = controller;
    const session = this.session;
    let delay = 1000;
    const loop = async (): Promise<void> => {
      while (!controller.signal.aborted) {
        try {
          await this.api.listen(session, (m) => this.render(m), controller.signal);
          delay = 1000; // normal end of stream: reconnect promptly
        } catch (error) {
          if (controller.signal.aborted) return;
          if (error instanceof ApiError && (error.status === 401 || error.status === 404)) {
            return; // conversation gone or widget disabled
          }
          delay = Math.min(delay * 2, 30000);
        }
        await new Promise((resolve) => setTimeout(resolve, delay));
      }
    };
    void loop();
  }
}

async function init(): Promise<void> {
  const script = document.currentScript as HTMLScriptElement | null;
  const key = script?.dataset.key;
  if (!script || !key || document.getElementById(HOST_ID)) return;
  const base = (script.dataset.api || new URL(script.src).origin).replace(/\/$/, "");
  const api = new WidgetApi(base, key);
  let config: WidgetConfig;
  try {
    config = await api.config();
  } catch (error) {
    console.warn("SupportPilot: chat widget unavailable", error);
    return;
  }
  const locale = pickLocale(script.dataset.locale, config.locale);
  const start = (): void =>
    new ChatWidget(api, config, locale, texts(locale), `supportpilot:${key}`).mount();
  if (document.body) start();
  else document.addEventListener("DOMContentLoaded", start, { once: true });
}

void init();
