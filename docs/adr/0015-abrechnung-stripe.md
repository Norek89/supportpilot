# ADR 0015: Abrechnung mit Stripe, Testphase und Tarifgrenzen

- **Status:** Angenommen (2026-10-03), umgesetzt in v1.1.0

## Kontext

Für den Verkauf werden Abonnements benötigt: kostenlose Testphase, monatliche Tarife,
Rechnungen, Zahlungsausfälle und Kündigungen. Kartendaten sollen nie bei SupportPilot liegen
(PCI DSS), und die Lösung muss für Selbstbetreiber auch ohne Abrechnung funktionieren.

## Entscheidung

- **Stripe** hinter einer schmalen Schnittstelle `BillingProvider`:
  - Kunden zahlen auf Stripes gehosteter **Checkout-Seite** und verwalten Zahlungsmethode,
    Rechnungen, Tarifwechsel und Kündigung im **Stripe Customer Portal**.
  - Eine `FakeBillingProvider`-Variante (Tests, CI, Demo) ruft Stripe nicht auf, prüft
    Webhook-Signaturen aber genauso.
  - `BILLING_PROVIDER=none` schaltet die Abrechnung ab: Jedes Unternehmen ist unbegrenzt.
- **Tarife im Code** (`app/modules/billing/plans.py`) mit Grenzen; die tatsächlichen Preise legt der
  Betreiber in Stripe fest (`STRIPE_PRICE_*`):

  | Tarif | Preis netto/Monat | Gespräche/Monat | Dokumente | Teammitglieder |
  |---|---|---|---|---|
  | Testphase (14 Tage) | 0 € | 2.000 | 100 | 10 |
  | Starter | 49 € | 500 | 25 | 3 |
  | Business | 149 € | 2.000 | 100 | 10 |
  | Pro | 349 € | 10.000 | 500 | 50 |

- **Datenmodell:** Tabelle `subscriptions` (eine je Unternehmen, `company_id NOT NULL`, RLS)
  und `billing_events` (nur Stripe-Event-IDs zur Idempotenz, Plattformtabelle).
- **Webhooks** (`POST /api/v1/billing/webhook`):
  - Authentifiziert ausschließlich über die Signatur im Header `Stripe-Signature` (HMAC,
    5 Minuten Toleranz gegen Wiederholung); von CSRF ausgenommen.
  - Jedes Event wird genau einmal verarbeitet. Ältere, verspätet zugestellte Events werden
    ignoriert (Zeitstempel je Abo).
  - Das Unternehmen wird über `metadata.company_id` (beim Checkout gesetzt) oder die
    Stripe-Kunden-ID gefunden.
- **Zugriff:**
  - Aktiv sind die laufende Testphase, ein aktives Abo und eine offene Zahlung innerhalb von
    `BILLING_GRACE_DAYS` (7 Tage).
  - Sonst ist das Unternehmen **inaktiv**: Der Website-Chat ist aus, Uploads und Einladungen
    sind gesperrt. Die Anwendung bleibt nutzbar (Datenexport, Tarif wählen), es wird nichts
    gelöscht.
- **Grenzen:**
  - Dokumente und Teammitglieder: Neue Einträge werden mit klarer Fehlermeldung abgelehnt.
  - Gespräche je Kalendermonat: Darüber hinaus antwortet der Assistent nicht mehr und übergibt
    an das Team (Grund `plan_limit`). Für Endkunden geht keine Anfrage verloren. Bereits
    begonnene Gespräche behalten den Assistenten.

## Konsequenzen

- Keine Kartendaten, keine eigene Rechnungsstellung: Stripe erstellt Rechnungen, versendet
  Zahlungserinnerungen und kümmert sich um Zahlungsmethoden (SEPA-Lastschrift, Karte).
- An Stripe gehen nur Firmenname, E-Mail-Adresse der buchenden Person und die Unternehmens-ID.
  Stripe ist als Unterauftragnehmer aufzuführen (AVV, Datenschutz).
- Preise und Grenzen können ohne Codeänderung an Stripe angepasst werden. Neue Grenzwerte
  erfordern eine Änderung in `plans.py` (bewusst versioniert).
- Steuern: Für automatische Umsatzsteuerberechnung kann Stripe Tax aktiviert werden. Ohne
  Stripe Tax pflegt der Betreiber die Steuersätze in Stripe.
