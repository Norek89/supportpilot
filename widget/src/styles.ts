/** All styles live inside the shadow root, so the host page and the widget never interfere. */
export const STYLES = `
:host { all: initial; }
* { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
.launcher {
  position: fixed; bottom: 20px; width: 56px; height: 56px; border-radius: 50%; border: 0;
  background: var(--sp-color); color: var(--sp-on-color); cursor: pointer; z-index: 2147483000;
  box-shadow: 0 6px 20px rgba(15, 23, 42, .25); display: grid; place-items: center;
}
.launcher:focus-visible, button:focus-visible, textarea:focus-visible, a:focus-visible {
  outline: 3px solid #0f172a; outline-offset: 2px;
}
.launcher svg { width: 26px; height: 26px; }
.right { right: 20px; } .left { left: 20px; }
.panel {
  position: fixed; bottom: 88px; width: 370px; max-width: calc(100vw - 32px);
  height: 560px; max-height: calc(100vh - 110px); background: #fff; color: #0f172a;
  border-radius: 14px; box-shadow: 0 12px 40px rgba(15, 23, 42, .28); z-index: 2147483000;
  display: flex; flex-direction: column; overflow: hidden; font-size: 14px; line-height: 1.45;
}
.panel[hidden] { display: none; }
.header {
  background: var(--sp-color); color: var(--sp-on-color); padding: 14px 16px;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
}
.header h2 { margin: 0; font-size: 16px; font-weight: 600; }
.icon-button { background: transparent; border: 0; color: inherit; cursor: pointer; padding: 4px; border-radius: 6px; }
.icon-button svg { width: 20px; height: 20px; display: block; }
.log { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 10px; background: #f8fafc; }
.msg { max-width: 85%; padding: 9px 12px; border-radius: 12px; white-space: pre-wrap; word-wrap: break-word; }
.msg.visitor { align-self: flex-end; background: var(--sp-color); color: var(--sp-on-color); border-bottom-right-radius: 4px; }
.msg.bot, .msg.operator { align-self: flex-start; background: #fff; border: 1px solid #e2e8f0; border-bottom-left-radius: 4px; }
.msg.system { align-self: center; background: #fef3c7; color: #78350f; font-size: 13px; text-align: center; max-width: 95%; }
.sender { display: block; font-size: 11px; font-weight: 600; opacity: .7; margin-bottom: 2px; }
.sources { display: block; margin-top: 6px; font-size: 12px; color: #475569; }
.typing { align-self: flex-start; color: #64748b; font-size: 13px; font-style: italic; }
.error { background: #fef2f2; color: #991b1b; padding: 8px 12px; font-size: 13px; }
.footer { border-top: 1px solid #e2e8f0; padding: 10px 12px; background: #fff; }
.composer { display: flex; gap: 8px; align-items: flex-end; }
textarea {
  flex: 1; resize: none; border: 1px solid #cbd5e1; border-radius: 10px; padding: 8px 10px;
  font-size: 14px; min-height: 40px; max-height: 120px; color: #0f172a; background: #fff;
}
.send {
  background: var(--sp-color); color: var(--sp-on-color); border: 0; border-radius: 10px;
  padding: 0 14px; height: 40px; font-weight: 600; cursor: pointer;
}
.send:disabled { opacity: .6; cursor: not-allowed; }
.meta { display: flex; justify-content: space-between; gap: 8px; margin-top: 8px; font-size: 11px; color: #64748b; }
.link { background: none; border: 0; padding: 0; color: #334155; text-decoration: underline; cursor: pointer; font-size: 11px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
@media (max-width: 480px) {
  .panel { inset: 0; width: 100vw; max-width: 100vw; height: 100%; max-height: 100%; border-radius: 0; }
}
@media (prefers-reduced-motion: no-preference) {
  .panel { animation: sp-in .18s ease-out; }
  @keyframes sp-in { from { opacity: 0; transform: translateY(8px); } }
}
`;

/** Readable text color (black/white) for the brand color, following WCAG luminance. */
export function onColor(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return luminance > 0.4 ? "#0f172a" : "#ffffff";
}
