// Tiny stand-in for a customer's website (different origin than the app) used by e2e tests.
// GET /?key=wk_...&app=http://localhost:8080  → page that embeds the chat widget.
import { createServer } from "node:http";

const PORT = Number(process.env.CUSTOMER_SITE_PORT ?? 4173);
const escape = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

createServer((req, res) => {
  const url = new URL(req.url ?? "/", `http://${req.headers.host}`);
  const key = url.searchParams.get("key") ?? "";
  const app = url.searchParams.get("app") ?? "";
  if (!/^wk_[A-Za-z0-9_-]+$/.test(key) || !/^https?:\/\/[\w.:-]+$/.test(app)) {
    res.writeHead(400).end("key and app required");
    return;
  }
  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
  res.end(`<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Muster-Shop</title></head>
<body><h1>Muster-Shop</h1><p>Willkommen in unserem Shop.</p>
<script src="${escape(app)}/widget/v1.js" data-key="${escape(key)}" defer></script>
</body></html>`);
}).listen(PORT, "0.0.0.0", () => console.log(`customer site on :${PORT}`));
