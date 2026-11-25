/** All styles live inside the shadow root, so the host page and the widget never interfere. */
export const STYLES = `
:host { all: initial; }
* { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
.launcher {
  position: fixed; bottom: 20px; width: 56px; height: 56px; border-radius: 50%; border: 0;
  background: var(--sp-color); color: var(--sp-on-color); cursor: pointer; z-index: 2147483000;
  box-shadow: 0 8px 24px rgba(15, 23, 42, .22); display: grid; place-items: center;
  transition: transform .15s ease;
}
.launcher:focus-visible, button:focus-visible, textarea:focus-visible, a:focus-visible {
  outline: 3px solid #0f172a; outline-offset: 2px;
}
.launcher:hover { transform: scale(1.05); }
.launcher svg { width: 26px; height: 26px; }
.right { right: 20px; } .left { left: 20px; }
.panel {
  position: fixed; bottom: 88px; width: 370px; max-width: calc(100vw - 32px);
  height: 560px; max-height: calc(100vh - 110px); background: #fff; color: #0f172a;
  border-radius: 18px; box-shadow: 0 16px 48px rgba(15, 23, 42, .24); z-index: 2147483000;
  display: flex; flex-direction: column; overflow: hidden; font-size: 14px; line-height: 1.45;
}
.panel[hidden] { display: none; }
.header {
  background: var(--sp-color); color: var(--sp-on-color); padding: 16px 18px;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
}
.header h2 { margin: 0; font-size: 16px; font-weight: 600; }
.icon-button { background: transparent; border: 0; color: inherit; cursor: pointer; padding: 4px; border-radius: 6px; }
.icon-button svg { width: 20px; height: 20px; display: block; }
.log { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 8px; background: #f7f8fa; }
.msg { max-width: 85%; padding: 10px 14px; border-radius: 16px; white-space: pre-wrap; word-wrap: break-word; }
.msg.visitor { align-self: flex-end; background: var(--sp-color); color: var(--sp-on-color); border-bottom-right-radius: 5px; }
.msg.bot, .msg.operator { align-self: flex-start; background: #fff; border: 1px solid #e6e8ee; border-bottom-left-radius: 5px; box-shadow: 0 1px 2px rgba(15, 23, 42, .04); }
.msg.system { align-self: center; background: #fff; color: #475569; border: 1px solid #e6e8ee; border-radius: 999px; padding: 6px 12px; font-size: 12px; text-align: center; max-width: 95%; }
.sender { display: block; font-size: 11px; font-weight: 600; opacity: .7; margin-bottom: 2px; }
.sources { display: inline-block; margin-top: 8px; font-size: 12px; color: #475569; background: #f1f3f7; border-radius: 6px; padding: 2px 8px; }
.typing { align-self: flex-start; display: inline-flex; gap: 4px; padding: 12px 14px; background: #fff; border: 1px solid #e6e8ee; border-radius: 16px; border-bottom-left-radius: 5px; }
.typing .dot { width: 6px; height: 6px; border-radius: 50%; background: #94a3b8; }
@media (prefers-reduced-motion: no-preference) {
  .typing .dot { animation: sp-dot 1.2s infinite ease-in-out; }
  .typing .dot:nth-child(2) { animation-delay: .15s; } .typing .dot:nth-child(3) { animation-delay: .3s; }
  @keyframes sp-dot { 0%, 80%, 100% { opacity: .3; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-2px); } }
}
.error { background: #fef2f2; color: #991b1b; padding: 8px 12px; font-size: 13px; }
.footer { border-top: 1px solid #e2e8f0; padding: 10px 12px; background: #fff; }
.composer { display: flex; gap: 8px; align-items: flex-end; }
textarea {
  flex: 1; resize: none; border: 1px solid #d5d9e2; border-radius: 12px; padding: 9px 12px;
  font-size: 14px; min-height: 40px; max-height: 120px; color: #0f172a; background: #fff;
}
.send {
  background: var(--sp-color); color: var(--sp-on-color); border: 0; border-radius: 12px;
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
