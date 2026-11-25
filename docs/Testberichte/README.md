# Testberichte

Zu jeder Version wird ein Testbericht mit **allen** Tests und ihrem Ergebnis abgelegt –
bestandene wie fehlgeschlagene. Die Berichte werden aus den JUnit-Ausgaben mit
`backend/scripts/test_report.py` erzeugt.

| Version | Phase | Backend | End-to-End | Bericht |
|---|---|---|---|---|
| v0.1.0 | 1 – Grundgerüst und Authentifizierung | 49/49 ✅ | 3/3 ✅ | [v0.1.0.md](v0.1.0.md) |
| v0.2.0 | 2 – Mandantentrennung (RLS) | 77/77 ✅ (davon 28 Isolation) | 3/3 ✅ | [v0.2.0.md](v0.2.0.md) |
| v0.3.0 | 3 – Wissensdatenbank und KI-Antworten | 147/147 ✅ (davon 39 Isolation) | 4/4 ✅ | [v0.3.0.md](v0.3.0.md) |
| v0.4.0 | 4 – Chat-Widget für Websites | 181/181 ✅ (davon 47 Isolation) | 5/5 ✅ | [v0.4.0.md](v0.4.0.md) |
| v0.5.0 | 5 – Übergabe, Posteingang, Tickets | 202/202 ✅ (davon 57 Isolation) | 6/6 ✅ | [v0.5.0.md](v0.5.0.md) |
| v0.6.0 | 6 – Dashboards (Unternehmen, Plattform) | 222/222 ✅ (davon 62 Isolation) | 8/8 ✅ | [v0.6.0.md](v0.6.0.md) |
| v1.0.0 | 7 – Härtung, DSGVO, Betrieb | 242/242 ✅ (davon 66 Isolation) | 11/11 ✅ | [v1.0.0.md](v1.0.0.md) |
| v1.1.0 | 8 – Abrechnung mit Stripe | 261/261 ✅ (davon 72 Isolation) | 12/12 ✅ | [v1.1.0.md](v1.1.0.md) |
| v1.2.0 | 9 – Neues Design mit Dunkelmodus | 264/264 ✅ (davon 72 Isolation) | 12/12 ✅ | [v1.2.0.md](v1.2.0.md) |
| v1.3.0 | 10 – Suche und Benachrichtigungen | 273/273 ✅ (davon 74 Isolation) | 13/13 ✅ | [v1.3.0.md](v1.3.0.md) |

## Ergebnisse jedes CI-Laufs

Jeder Lauf der GitHub-Actions-Pipeline veröffentlicht seine Ergebnisse – auch wenn Tests
fehlschlagen:

- **Zusammenfassung:** *Actions* → gewünschter Lauf → *Summary* (Tabelle aller Tests).
- **Artefakte** (90 Tage aufbewahrt): `testergebnisse-backend` (JUnit-XML) und
  `testergebnisse-e2e` (JUnit-XML, Playwright-HTML-Bericht, Traces fehlgeschlagener Tests).

## Bericht lokal erzeugen

```bash
cd backend && uv run pytest --junitxml=reports/backend-junit.xml
cd ../frontend && npm run test:e2e        # schreibt reports/e2e-junit.xml
cd .. && python backend/scripts/test_report.py --title "Backend" backend/reports/backend-junit.xml
```
