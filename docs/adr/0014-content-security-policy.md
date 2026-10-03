# ADR 0014: Content Security Policy mit Nonce je Anfrage

- **Status:** Angenommen (2026-10-03), umgesetzt in v1.0.0

## Kontext

Bis v0.6 erlaubte die CSP `script-src 'unsafe-inline'`, weil Next.js Inline-Skripte für die
Hydrierung benötigt. Damit wäre eine eingeschleuste Inline-Skriptzeile (XSS) ausführbar,
falls an anderer Stelle ein Fehler Code in die Seite bringt.

## Entscheidung

- `src/proxy.ts` erzeugt **je Anfrage eine zufällige Nonce** und setzt die CSP sowohl auf die
  Anfrage (Next.js versieht damit seine Skripte) als auch auf die Antwort:
  `script-src 'self' 'nonce-…' 'strict-dynamic'` – kein `'unsafe-inline'` für Skripte.
- `'strict-dynamic'` erlaubt Skripte, die von vertrauenswürdigen Skripten nachgeladen werden
  (z. B. die Widget-Vorschau), aber keine eingeschleusten.
- Alle Seiten werden dynamisch gerendert (`connection()` im Layout), damit jede Antwort eine
  eigene Nonce trägt. Statische Dateien erhalten eine restriktive Fallback-CSP.
- `style-src` behält `'unsafe-inline'`, weil React-`style`-Attribute keine Nonce tragen können;
  über CSS lässt sich kein Code ausführen.
- Weitere Header bleiben: `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'self'`,
  `form-action 'self'`, HSTS (in Caddy).

## Konsequenzen

- Ein End-to-End-Test prüft:
  - den Header und dass die Nonce bei jeder Anfrage neu ist;
  - dass die Seite ohne CSP-Verstöße funktioniert;
  - dass ein eingeschleustes Inline-Skript vom Browser blockiert wird.
- Kein statisches Prerendering der App-Seiten mehr. Für eine angemeldete Anwendung ist das
  unerheblich.
