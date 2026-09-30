# Chat-Widget

Einbettbares Chat-Widget für die Websites der Kunden: ein einzelnes Skript ohne Abhängigkeiten
(TypeScript, gebündelt mit esbuild, ~13 KB).

## Einbindung

```html
<script src="https://app.ihr-anbieter.de/widget/v1.js" data-key="wk_…" defer></script>
```

| Attribut      | Bedeutung                                                          |
| ------------- | ------------------------------------------------------------------ |
| `data-key`    | öffentlicher Widget-Schlüssel (Pflicht)                            |
| `data-locale` | `de` oder `en` (optional, sonst Browsersprache)                    |
| `data-api`    | abweichende API-Adresse (optional, Standard: Herkunft des Skripts) |

Details für Kunden: [`docs/vorlagen/Widget-Einbindung.md`](../docs/vorlagen/Widget-Einbindung.md).
Sicherheitsmodell: [ADR 0011](../docs/adr/0011-widget-sicherheitsmodell.md).

## Entwicklung

```bash
npm ci
npm run typecheck
npm run build                                    # → dist/v1.js (Größenlimit 25 KB)
WIDGET_OUT_DIR=../frontend/public/widget npm run build   # für "npm run dev" im Frontend
```

Das Frontend-Docker-Image baut das Widget automatisch mit und liefert es unter
`/widget/v1.js` aus. Getestet wird es per Playwright (`frontend/e2e/widget.spec.ts`) auf einer
eigenen „Kunden-Website“ mit anderer Herkunft (`frontend/e2e/customer-site.mjs`).

## Grundsätze

- Kein Speichern und keine Unterhaltung, bevor der Besucher eine Nachricht sendet.
- Keine Cookies; Sitzung nur im `sessionStorage` des Tabs.
- Alle Inhalte per `textContent` – nie als HTML.
- Shadow DOM: keine Stilkonflikte mit der Website.
