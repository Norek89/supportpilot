# Änderungsprotokoll

Alle nennenswerten Änderungen an diesem Projekt werden in dieser Datei dokumentiert.

Das Format basiert auf [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
und dieses Projekt folgt [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

## [1.3.0] – 2026-11-25

Phase 10: Suche und Benachrichtigungen.

### Hinzugefügt

- **Suche** (Strg+K / Cmd+K oder Suchfeld oben):
  - durchsucht Gespräche (Nachrichtentext), Tickets (Betreff, Nummer wie „#12“), FAQ und
    Dokumente des eigenen Unternehmens;
  - Treffer gruppiert und per Tastatur auswählbar; Enter öffnet das Gespräch bzw. die
    Wissensdatenbank.
- **Benachrichtigungsglocke** mit Zahl der ungelesenen Meldungen:
  - neue Anfragen, die auf das Team warten;
  - Ihnen zugewiesene Tickets;
  - für Administratoren: Dokumente, die nicht verarbeitet werden konnten.

  „Alle als gelesen markieren“ gilt je Person. Berücksichtigt werden die letzten 14 Tage.
- API: `GET /search?q=`, `GET /notifications`, `POST /notifications/seen`; Migration 0008
  (`users.notifications_seen_at`).

### Sicherheit

- Suche und Benachrichtigungen laufen in der Mandantensitzung (RLS) und filtern zusätzlich nach
  Unternehmen; Isolationstests belegen, dass auch bei identischem Text nie Treffer anderer
  Unternehmen erscheinen. Platzhalter (`%`, `_`) werden wörtlich gesucht; Rate-Limit je Person.

## [1.2.0] – 2026-11-25

Phase 9: Neues Design.

### Hinzugefügt

- **Neues Designsystem** (ADR 0016): überarbeitete Farben, Schrift, Abstände, Schatten und Rundungen.
- **Dunkelmodus** mit Auswahl Hell / Dunkel / System; die Wahl wird ohne Flackern übernommen.
- **Navigation** in Gruppen (Arbeit, Wissen, Verwaltung) mit Icons und einem Zähler für wartende
  Gespräche; Profil, Farbschema und Sprache in der Seitenleiste.
- **Posteingang im Chat-Stil:** Nachrichten als Sprechblasen, der Assistent mit Symbol und
  Quellen-Chips, Systemhinweise als dezente Markierung.
- **Anmeldung und Registrierung** zweispaltig mit Produktvorstellung (auf großen Bildschirmen).
- **Übersicht:** Kennzahlen-Kacheln mit Icons; Ladeplatzhalter (Skeletons) statt Ladekreisel.
- **Eigene Bestätigungsdialoge** statt der Browser-Standarddialoge (zugänglich, mit Kennzeichnung
  gefährlicher Aktionen).
- Eigene Dateiauswahl in der Wissensdatenbank (in der Sprache der Oberfläche).
- **Chat-Widget:** rundere Formen, Sprechblasen, animierte Tipp-Anzeige.

### Behoben

- Relative Zeitangaben („vor 2 Min.“) aktualisieren sich und lösen keine Konsolenwarnung mehr aus.
- Im Superadmin-Bereich: Kopfzeile mit Farbschema-Auswahl.

## [1.1.2] – 2026-11-25

Sicherheitsupdate.

### Sicherheit

- **Next.js 16.3.7 → 16.4.6** (inkl. `eslint-config-next`):
  - Die automatische Abhängigkeitsprüfung der CI (`npm audit`) meldete inzwischen
    veröffentlichte Schwachstellen, darunter eine als kritisch eingestufte.
  - Betroffen sind unter anderem die Bildoptimierung (SSRF, SVG), `use cache`, Server Actions und
    Antwort-Weiterleitung im Self-Hosting.
  - Danach meldet `npm audit` für die Produktionsabhängigkeiten keine Schwachstellen mehr.

## [1.1.1] – 2026-11-25

Sicherheitsupdate.

### Sicherheit

- Abhängigkeiten mit inzwischen veröffentlichten Schwachstellen aktualisiert. Gefunden hat sie
  die automatische Abhängigkeitsprüfung der CI (`pip-audit`, 24 Meldungen in 4 Paketen):
  - **pypdf** 6.19.0 → 7.1.1 (verarbeitet hochgeladene PDFs, daher besonders relevant);
  - certifi 2026.7.22 → 2026.11.20;
  - dnspython 2.8.0 → 2.9.2;
  - opentelemetry-api 1.45.0 → 1.45.2.
- Alle 261 Backend-Tests (inkl. PDF-Verarbeitung) bestehen mit den neuen Versionen.

## [1.1.0] – 2026-10-03

Phase 8: Abrechnung mit Stripe.

### Hinzugefügt

- **14 Tage kostenlose Testphase** für neue Unternehmen (Umfang Business, ohne Zahlungsdaten);
  bestehende Unternehmen starten mit dem Update eine neue Testphase.
- **Tarife** Starter, Business und Pro mit Grenzen für Gespräche pro Monat, Dokumente und
  Teammitglieder (ADR 0015).
- **Seite „Abrechnung“:**
  - Tarif, Status und Nutzung;
  - Tarifwahl über **Stripe Checkout**;
  - **Stripe-Kundenportal** für Rechnungen, Zahlungsmethode, Tarifwechsel und Kündigung.
- **Stripe-Webhooks** mit Signaturprüfung, Schutz vor Doppelverarbeitung und Reihenfolgeprüfung.
- **Zugriffsregeln:**
  - Bei abgelaufener Testphase, Kündigung oder einer Zahlung, die länger als 7 Tage offen ist,
    werden der Website-Chat, Uploads und Einladungen gesperrt. Daten und Export bleiben
    erhalten.
  - Ist das Monatskontingent erreicht, übergibt der Assistent neue Gespräche an das Team (Grund
    „Monatliches Kontingent erreicht“).
- Hinweisleiste bei endender Testphase, offener Zahlung oder inaktivem Abo.
- Superadmin: Tarif und Status je Unternehmen, geschätzter monatlicher Umsatz (MRR).
- `BILLING_PROVIDER=none` für Installationen ohne Abrechnung (unbegrenzte Nutzung).
- Betriebshandbuch: Einrichtung von Stripe (Preise, Webhook, Kundenportal).

### Sicherheit

- Webhooks werden nur mit gültiger Stripe-Signatur (HMAC, max. 5 Minuten alt) verarbeitet;
  gefälschte oder wiederholte Aufrufe werden abgelehnt.
- Keine Kartendaten bei SupportPilot. An Stripe gehen nur Firmenname, E-Mail der buchenden
  Person und Unternehmens-ID.
- Row-Level Security für `subscriptions`; Isolationstests für Status, Nutzung, Checkout und
  Webhooks zwischen Unternehmen.

## [1.0.0] – 2026-10-03

Phase 7: Härtung, DSGVO-Funktionen, Produktivbetrieb und vollständige Dokumentation. Erste
vollständige Version mit allen MVP-Funktionen.

### Hinzugefügt

- **Aufbewahrungsfrist** je Unternehmen (Seite „Unternehmen“, 30 Tage bis 3 Jahre, Standard
  180 Tage). Gespräche ohne Aktivität werden danach automatisch und endgültig gelöscht.
- **Datenexport** (Art. 15/20 DSGVO): alle Daten eines Unternehmens als ZIP-Archiv mit
  JSON-Dateien und Originaldokumenten, ohne Passwort-/Token-Hashes und Schlüssel.
- **Löschung des Unternehmens mit 30 Tagen Karenzzeit:**
  - Ablauf: Antrag durch Administratoren (Bestätigung mit Firmenname und Passwort) oder den
    Superadmin; sofortige Sperre und E-Mail an alle Administratoren; endgültige Löschung aller
    Daten und Dateien nach 30 Tagen.
  - Der Superadmin kann die Löschung bis dahin abbrechen.
- **Tägliche Wartung** (neuer Dienst `scheduler` mit Celery Beat, CLI `run-maintenance`):
  - Aufbewahrungsfristen anwenden;
  - abgelaufene Tokens entfernen;
  - fällige Löschungen ausführen.
- **Produktivbetrieb:** `infra/docker-compose.prod.yml` und `infra/Caddyfile.production`:
  - automatisches HTTPS, HSTS, Neustart-Richtlinien;
  - Datenbank-Port geschlossen, Mailpit deaktiviert.
- **Sicherung und Wiederherstellung:** `infra/scripts/backup.sh` (Datenbank und Dateien,
  14 Tage Aufbewahrung) und `infra/scripts/restore.sh`.
- Vollständiges **Betriebshandbuch** (Hetzner-Einrichtung, Wartung, Sicherung, Updates,
  Überwachung).
- Vorlage **AVV** (Art. 28 DSGVO) mit TOM und Unterauftragnehmern (*keine Rechtsberatung*).
- ADR 0013 (Aufbewahrung, Export, Löschung) und ADR 0014 (CSP mit Nonce); Testbericht
  `docs/Testberichte/v1.0.0.md`.

### Sicherheit

- **Content Security Policy mit Nonce je Anfrage** und `'strict-dynamic'`: Es gibt kein
  `'unsafe-inline'` für Skripte mehr; eingeschleuste Skripte werden blockiert (E2E-Test).
- CI prüft Abhängigkeiten auf bekannte Schwachstellen (`pip-audit`, `npm audit`), Betriebsskripte
  (`shellcheck`) und die Produktionskonfiguration (`docker compose config`).
- Isolationstests: Export, Löschantrag, Aufbewahrung und endgültige Löschung betreffen nie Daten
  anderer Unternehmen.

### Geändert

- Datenschutzerklärungs-Baustein und Widget-Hinweise nennen die nun verfügbare automatische
  Löschfrist.
- Datenbank: Spalte `companies.deletion_scheduled_for`, Prüfregel für `retention_days`,
  Index für die Aufbewahrungslöschung (Migration 0006).

## [0.6.0] – 2026-10-03

Phase 6: Dashboards für Unternehmen und Plattformbetreiber.

### Hinzugefügt

- **Übersicht (Unternehmens-Dashboard)** für Administratoren und Operatoren, Zeitraum 7/30/90
  Tage: Gespräche, Anteil *automatisch gelöst* (ohne Übergabe), an das Team übergeben, offene
  Tickets und wartende Gespräche, erste Antwort des Teams (Median nach der Übergabe),
  Gespräche pro Tag als Balkendiagramm (mit Tabellenansicht), Gründe für Übergaben.
- **Wissenslücken:** unbeantwortete Kundenfragen, nach Wortlaut gruppiert und nach Häufigkeit
  sortiert. Administratoren beantworten sie direkt als FAQ oder markieren sie als erledigt.
- **Superadmin-Bereich:** Plattform-Kennzahlen, Unternehmensliste mit Suche und Statusfilter,
  Nutzung je Unternehmen (aktive Nutzer, Gespräche, KI-Antworten, Tokens, Dokumente, Speicher,
  letzte Aktivität), Ansprechpartner, Verlauf, Unternehmen sperren und entsperren.
- API: `GET /dashboard/stats`, `GET /dashboard/knowledge-gaps`,
  `POST /dashboard/knowledge-gaps/{id}/resolve`, `GET /platform/overview`,
  `GET /platform/companies`, `GET /platform/companies/{id}`,
  `POST /platform/companies/{id}/deactivate|activate`.
- ADR 0012 (Kennzahlen aus vorhandenen Daten); Testbericht `docs/Testberichte/v0.6.0.md`.

### Sicherheit

- Gesperrte Unternehmen: laufende Sitzungen enden sofort, Refresh-Tokens werden widerrufen,
  Anmeldung und Website-Chat sind blockiert; jede Sperrung steht im Plattform-Audit-Log.
- Der Superadmin sieht nur Nutzungszahlen, keine Gesprächsinhalte, Dokumente oder Endkundendaten.
- Isolationstests: Kennzahlen und Wissenslücken mischen nie Unternehmen, auch nicht bei identischen
  Fragen; fremde Wissenslücken können nicht erledigt werden.

### Geändert

- Posteingang: veraltetes `DISTINCT ON`-Muster durch `distinct_on` ersetzt (keine Verhaltensänderung).

## [0.5.0] – 2026-10-03

Phase 5: Übergabe an Menschen, Posteingang und Tickets.

### Hinzugefügt

- **Posteingang** für Administratoren und Operatoren: Ansichten Wartet / In Bearbeitung /
  Mit Assistent / Beendet, „Nur meine“, Live-Aktualisierung per Server-Sent Events, Zahl der
  wartenden Gespräche im Browser-Tab, optionaler Hinweiston.
- **Übernehmen, antworten, zurückgeben, beenden:** Antworten des Teams erscheinen beim Kunden in
  Echtzeit; Antworten übernehmen das Gespräch automatisch; der Assistent schweigt, solange ein
  Mensch zuständig ist.
- **Tickets** mit fortlaufender Nummer je Unternehmen, Status (offen, in Bearbeitung, gelöst),
  Zuständigkeit und internen Notizen; erneute Übergabe öffnet das Ticket wieder.
- **Wissenslücken:** Fragen ohne passende Antwort werden für das Dashboard (Phase 6) gespeichert.
- Widget: Nach dem Beenden eines Gesprächs startet die nächste Nachricht automatisch ein neues.
- Seiten „Posteingang“ und „Tickets“ (Deutsch/Englisch); Benutzerhandbuch für Operatoren.
- Testbericht `docs/Testberichte/v0.5.0.md` (aus dem CI-Lauf).

### Sicherheit

- Row-Level Security für `tickets`, `ticket_notes` und `knowledge_gaps`; Isolationstests für
  Posteingang, Tickets, Zuweisungen und Live-Ereignisse zwischen Unternehmen.
- Live-Ereignisse je Unternehmen getrennt; Kunden sehen keine Namen von Mitarbeitenden und keine
  internen Notizen.

## [0.4.0] – 2026-10-01

Phase 4: Chat-Widget für die Websites der Kunden.

### Hinzugefügt

- Einbettbares Chat-Widget (`/widget/v1.js`, ~13 KB, ohne Abhängigkeiten): Shadow DOM,
  barrierearm (Dialog, Live-Region, Tastatur), mobil als Vollbild, Deutsch/Englisch,
  Farbe/Titel/Begrüßung/Position einstellbar, KI-Hinweis und Link zur Datenschutzerklärung.
- Öffentliche Widget-API: Konfiguration, Unterhaltung starten, Nachrichten, Verlauf,
  Übergabe an einen Menschen, Live-Updates per Server-Sent Events.
- Unterhaltungen, Nachrichten und **gespeicherte Antwort-Quellen** je KI-Antwort
  (Nachvollziehbarkeit); Übergabe setzt die Unterhaltung auf „wartet auf Mitarbeiter“.
- Kanal-Adapter-Schnittstelle (`ChannelAdapter`) für spätere Kanäle wie E-Mail oder WhatsApp.
- Admin-Seite „Website-Chat“: Aktivierung, freigegebene Websites, Darstellung,
  Einbindungscode, Vorschau, Schlüsselrotation.
- Vorlagen (Deutsch, keine Rechtsberatung): Hinweise zur Widget-Einbindung inkl.
  Einwilligungsfrage und Baustein für die Datenschutzerklärung.
- ADR 0011 (Sicherheits- und Datenschutzmodell des Widgets); Testbericht
  `docs/Testberichte/v0.4.0.md`; CI-Job für das Widget (Typen, Format, Build mit Größenlimit).

### Sicherheit

- Widget nur auf freigegebenen Websites (Origin-Prüfung), CORS nur für die Widget-API und ohne
  Credentials, Besucher-Token nur als Hash gespeichert und nie in URLs, keine Cookies.
- Darstellung ausschließlich als Text – eingeschleustes HTML wird nicht ausgeführt.
- Row-Level Security für `channels`, `conversations`, `messages`, `message_sources`; zwei neue,
  eng begrenzte Nachschlagefunktionen; Isolationstests erweitert.
- Rate-Limits für Widget-Konfiguration, Unterhaltungsstart und Nachrichten.
- Registrierungs-Limit je IP konfigurierbar (`REGISTER_RATE_LIMIT_PER_HOUR`, Standard 5).

## [0.3.0] – 2026-09-30

Phase 3: Wissensdatenbank und KI-Antworten (RAG).

### Hinzugefügt

- Upload von PDF- und Textdateien: Typprüfung anhand des Inhalts, Größen- und Seitenlimit,
  Virenscan mit ClamAV (bei Ausfall wird abgelehnt), Duplikaterkennung.
- Verschlüsselte Dateiablage (AES-256-GCM) mit eigenem Datenschlüssel je Unternehmen und
  kryptografischer Bindung an den Speicherort.
- Hintergrundverarbeitung (Celery): Textextraktion, Aufteilung in Abschnitte mit Überlappung,
  Embeddings mit dem selbst gehosteten Modell BAAI/bge-m3, Neuverarbeitung.
- Häufige Fragen (FAQ) anlegen, bearbeiten, deaktivieren und löschen.
- Vektorsuche mit pgvector (HNSW, Kosinus), stets auf das eigene Unternehmen beschränkt.
- Antworten mit Claude (Haiku 4.5, wahlweise Sonnet 5.5) ausschließlich aus den gefundenen
  Abschnitten, mit Quellenangabe; Übergabe an einen Menschen bei niedriger Übereinstimmung,
  fehlendem Wissen, Ablehnung durch das Modell oder Dienstausfall – ohne zu raten.
- Schutz vor Prompt-Injection: maskierte Kontext- und Fragenblöcke, keine Werkzeuge,
  Ausgabe nur als Text.
- Oberfläche „Wissensdatenbank“ mit Dokumenten, FAQ, Antworttest und KI-Einstellungen
  (Schwellenwert, Modell) je Unternehmen.
- Docker-Dienste `embeddings` (text-embeddings-inference) und `clamav` im Profil `full`.
- ADR 0010 (Antwortentscheidung und Prompt-Schutz); Testbericht `docs/Testberichte/v0.3.0.md`.

### Behoben

- Der Celery-Worker lädt alle Datenmodelle, bevor Dokumente verarbeitet werden.
- Die FAQ-Liste aktualisiert sich automatisch, bis neue Einträge verarbeitet sind.

### Sicherheit

- Rate-Limits verwenden ein gleitendes Zeitfenster; an Fenstergrenzen ist keine doppelte Anzahl
  von Versuchen mehr möglich.
- Row-Level Security auch für `documents`, `faq_items` und `chunks`; Isolationstests für
  Vektorsuche, Dokumente, FAQ und verschlüsselte Dateien.

## [0.2.0] – 2026-09-30

Phase 2: Mandantentrennung auf Datenbankebene.

### Hinzugefügt

- PostgreSQL Row-Level Security (aktiviert und erzwungen) auf allen Mandantentabellen und auf
  `companies`, jeweils für Lesen und Schreiben; ohne Mandantenkontext ist nichts sichtbar.
- Eng begrenzte `SECURITY DEFINER`-Funktionen für das Nachschlagen vor dem Login (E-Mail,
  Einmal-Token, Refresh-Token, Kurzname); Eigentümerrolle `app_auth_lookup` ohne Login und nur
  mit spaltenweisen Leserechten.
- 28 Isolationstests: Lesen, Einfügen, Ändern, Löschen und Verschieben fremder Daten, Ende des
  Mandantenkontexts mit der Transaktion, vergessene Filter im Anwendungscode sowie
  Katalogprüfungen, die künftige Tabellen ohne RLS verhindern.
- Testbericht `docs/Testberichte/v0.2.0.md`.

### Geändert

- Anmeldung, Token-Verarbeitung und Registrierung ermitteln den Mandanten über die neuen
  Nachschlagefunktionen und lesen anschließend nur unter RLS.
- Pull Requests werden per Merge-Commit zusammengeführt.

## [0.1.0] – 2026-09-30

Phase 1: Grundgerüst und Authentifizierung.

### Hinzugefügt

- Monorepo-Struktur (`backend`, `frontend`, `widget`, `infra`, `docs`) mit Git-, Editor- und
  Umgebungsvorlagen.
- Architekturentscheidungen (ADR 0001–0009) in `docs/adr/`.
- Backend (FastAPI, SQLAlchemy 2, Alembic) mit einheitlichem Fehlerformat, strukturiertem
  Logging ohne personenbezogene Daten, Request-IDs, Sicherheits-Headern sowie Health- und
  Readiness-Endpunkten.
- Datenmodell: Unternehmen, Benutzer, Einmal-Token, Refresh-Token, Audit-Log sowie
  Plattform-Admins mit eigenen Tabellen.
- Getrennte Datenbankrollen (`app_user`, `app_platform`) mit minimalen Rechten; das Audit-Log
  ist für die Anwendung nur anfügbar.
- Firmenregistrierung mit E-Mail-Bestätigung (ohne Preisgabe bestehender Konten).
- Anmeldung mit kurzlebigem JWT und rotierendem Refresh-Token in httpOnly-Cookies,
  Erkennung wiederverwendeter Refresh-Token, CSRF-Schutz (Double-Submit + Origin-Prüfung).
- Passwort vergessen/zurücksetzen, Passwort ändern (meldet andere Geräte ab).
- Team-Verwaltung: Operatoren und Administratoren einladen, Rollen ändern, deaktivieren;
  Schutz vor dem Entfernen des letzten Administrators.
- Plattform-Administration: separates Login und CLI-Befehl `create-superadmin`.
- Rate-Limits für Registrierung, Anmeldung, Token- und E-Mail-Aktionen (Redis).
- Transaktionale E-Mails auf Deutsch und Englisch, Versand über Celery.
- Frontend (Next.js 16, Tailwind, next-intl) auf Deutsch und Englisch: Registrierung,
  Anmeldung, E-Mail-Bestätigung, Passwort-Seiten, Einladung annehmen, Übersicht, Team,
  Mein Konto, Plattform-Login.
- Docker-Compose-Umgebung mit PostgreSQL/pgvector, Redis, Mailpit, Caddy, Backend, Worker und
  Frontend.
- GitHub-Actions-CI: Lint, Typprüfung, Tests, Build und End-to-End-Tests.
- Veröffentlichung aller Testergebnisse (bestanden und fehlgeschlagen) in jedem CI-Lauf als
  Zusammenfassung und Artefakt; versionierter Testbericht unter `docs/Testberichte/`.
- Deutschsprachige Projektdokumentation, PR- und Issue-Vorlagen.

### Sicherheit

- Passwort-Hashing mit Argon2id, Mindestlänge 12 Zeichen.
- 49 automatisierte Backend-Tests und 3 End-to-End-Tests, u. a. zu Token-Diebstahl, CSRF, Rate-Limits,
  Rollenrechten, Datenbankrechten und Zugriff auf fremde Unternehmen.

[Unveröffentlicht]: https://github.com/Norek89/supportpilot/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/Norek89/supportpilot/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Norek89/supportpilot/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Norek89/supportpilot/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Norek89/supportpilot/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Norek89/supportpilot/releases/tag/v0.1.0
