# Datenschutz und Sicherheit

Überblick über die technischen und organisatorischen Maßnahmen (TOM), den Datenfluss und
Unterauftragnehmer. *Keine Rechtsberatung.* Das Dokument wird mit jeder Phase fortgeschrieben.

> Stand: Version 1.0.0

## 1. Grundsätze

- **Hosting in der EU** (geplant: Hetzner, Deutschland).
- **Datenminimierung:** Es werden nur Daten erhoben, die für den Betrieb nötig sind.
- **Mandantentrennung** auf Datenbank- und Anwendungsebene (siehe ADR 0002).
- **Keine personenbezogenen Daten in Logs:** Protokolliert werden Ereignisse und technische
  IDs, keine E-Mail-Adressen, Namen, Nachrichteninhalte, Passwörter oder Token.

## 2. Verarbeitete Daten

| Kategorie | Daten | Zweck | Speicherung |
|---|---|---|---|
| Unternehmen | Name, Kurzname, Sprache | Vertragserfüllung | bis zur Löschung des Mandanten |
| Benutzer | E-Mail, optional Name, Rolle, Passwort-Hash, Zeitpunkte (Bestätigung, letzte Anmeldung) | Zugang, Rechteverwaltung | bis zur Löschung des Kontos |
| Sitzungen | Hash des Refresh-Tokens, Ablauf, Widerruf | sichere Anmeldung | bis Ablauf, danach tägliche Bereinigung |
| Einmal-Token | Hash, Zweck, Ablauf | E-Mail-Bestätigung, Passwort, Einladung | bis Ablauf, danach tägliche Bereinigung |
| Audit-Log | Aktion, Zeitpunkt, handelnde Benutzer-ID, betroffene Objekt-ID | Nachvollziehbarkeit von Admin-Aktionen | gemäß Aufbewahrungsfrist |
| Wissensdokumente | Hochgeladene Dateien (verschlüsselt), Titel, Dateiname, Größe, Prüfsumme | Beantwortung von Kundenfragen | bis zur Löschung durch den Kunden |
| Wissensabschnitte | Textabschnitte und deren Vektoren (Embeddings), FAQ-Einträge | Suche nach passenden Antworten | bis zur Löschung des Dokuments/Eintrags |
| Chat-Unterhaltungen | Nachrichten der Website-Besucher und Antworten, Zeitpunkte, Status, Hash des Besucher-Tokens | Beantwortung von Kundenanfragen | Aufbewahrungsfrist je Unternehmen (30 Tage bis 3 Jahre, Standard 180 Tage) nach der letzten Nachricht, dann automatische Löschung |
| Antwort-Quellen | verwendete Wissensabschnitte je Antwort (Rang, Übereinstimmung, Titel, Ausschnitt) | Nachvollziehbarkeit der KI-Antworten | wie die Unterhaltung |
| Tickets | Nummer, Betreff (erste Frage des Kunden), Status, Zuständige Person, Zeitpunkte | Bearbeitung übergebener Anfragen | wie die Unterhaltung |
| Interne Notizen | Text der Notiz, Verfasser, Zeitpunkt | Absprachen im Team | wie das Ticket |
| Wissenslücken | unbeantwortete Fragen, Grund, Übereinstimmung | Verbesserung der Wissensdatenbank | wie die Unterhaltung |
| Abonnement | Tarif, Status, Testphasen- und Periodenende, Stripe-Kunden- und Abo-ID (keine Zahlungsdaten) | Vertragserfüllung, Abrechnung | bis zur Löschung des Unternehmens; Rechnungen bei Stripe gemäß gesetzlicher Aufbewahrungspflicht |
| Stripe-Ereignisse | nur Ereignis-ID und Typ (Schutz vor Doppelverarbeitung) | Integrität der Abrechnung | unbegrenzt (kein Personenbezug) |

Gegenüber Website-Besuchern werden Mitarbeitende nur als „Team“ angezeigt (keine Namen).

Von Website-Besuchern werden **keine** IP-Adressen, Geräte-Kennungen oder Cookies gespeichert.
Eine Unterhaltung entsteht erst, wenn der Besucher eine Nachricht absendet.

**Hinweis für Kunden:** Die Wissensdatenbank soll nur Inhalte enthalten, die öffentlich an
Kunden weitergegeben werden dürfen (z. B. Versandbedingungen, Produkttexte). Personenbezogene
Daten gehören nicht hinein.

Rate-Limits speichern IP-Adressen und E-Mail-Adressen nur als Hash und nur für wenige Minuten in
Redis. Der Reverse-Proxy schreibt kein Zugriffsprotokoll mit IP-Adressen.

## 3. Technische Maßnahmen

**Zugangskontrolle**
- Passwörter mit Argon2id gehasht, Mindestlänge 12 Zeichen.
- Kurzlebige Zugriffstoken (10 Min.), rotierende Refresh-Token mit Diebstahlerkennung.
- Cookies: `httpOnly`, `Secure`, `SameSite`, `__Host-`-Präfix.
- CSRF-Schutz, Rate-Limits für Anmeldung, Registrierung und E-Mail-Aktionen.
- Sofortiger Entzug des Zugangs bei Deaktivierung von Benutzer oder Unternehmen.

**Trennungskontrolle**
- Jede Mandantentabelle mit `company_id NOT NULL`.
- PostgreSQL Row-Level Security auf allen Mandantentabellen, aktiviert und erzwungen, für Lesen
  und Schreiben; ohne gesetzten Mandanten ist nichts sichtbar (Default Deny).
- Zusätzliche Filterung nach Unternehmen im Anwendungscode (Defense in Depth).
- Getrennte Datenbankrollen mit minimalen Rechten; Plattformdaten für die Anwendung unsichtbar.
- **Plattformbetreiber (Superadmin):** sieht je Unternehmen nur Nutzungszahlen (z. B. Anzahl
  Gespräche, Tokens, Speicher) und die Kontaktdaten der Administratoren – keine Gesprächsinhalte,
  Dokumente oder Endkundendaten. Sperren und Entsperren von Unternehmen wird protokolliert
  (ADR 0006).
- **Dashboard-Kennzahlen** werden nur aus den Daten des eigenen Unternehmens berechnet
  (Row-Level Security plus Anwendungsfilter, durch Isolationstests belegt).
- Nachschlagen vor dem Login nur über eng begrenzte Datenbankfunktionen, die ausschließlich eine
  Unternehmens-ID zurückgeben.
- Automatisierte Nachweise (Isolationstests) in jedem CI-Lauf; siehe `docs/Testberichte/`.

**Integrität und Nachvollziehbarkeit**
- Audit-Log für administrative Aktionen, für die Anwendung nur anfügbar.
- Sicherheits-Header (HSTS, X-Frame-Options, Referrer-Policy, Permissions-Policy).
- Strenge Content Security Policy mit einer neuen Nonce je Seitenaufruf: Nur die eigenen,
  gekennzeichneten Skripte der Anwendung werden ausgeführt; eingeschleuster Code wird vom Browser
  blockiert (durch einen End-to-End-Test belegt).
- Abhängigkeiten werden in jedem CI-Lauf auf bekannte Schwachstellen geprüft (`pip-audit`,
  `npm audit`).

**Verschlüsselung**
- Transport: ausschließlich HTTPS (TLS über Caddy).
- Dateien: AES-256-GCM mit einem eigenen Datenschlüssel je Unternehmen; dieser ist mit einem
  Hauptschlüssel verschlüsselt. Der Speicherort ist kryptografisch an die Datei gebunden.

**Upload-Sicherheit**
- Der Dateityp wird anhand des Inhalts geprüft (nicht anhand der Endung); nur PDF und UTF-8-Text.
- Größenlimit 20 MB, Seitenlimit für PDFs.
- Virenscan mit ClamAV; ist der Scanner nicht erreichbar, wird der Upload abgelehnt.
- Dateinamen werden nur angezeigt, nie als Pfad verwendet.

**Chat-Widget (ADR 0011)**
- Nur auf vom Unternehmen freigegebenen Websites nutzbar (Origin-Prüfung bei jeder Anfrage).
- Keine Cookies; Besucher-Token nur im `sessionStorage` des Tabs, übertragen im Header.
- Darstellung ausschließlich als Text (kein HTML), in einem isolierten Shadow DOM.
- Hinweis auf KI-generierte Antworten (Art. 50 KI-VO).

**KI-Sicherheit**
- Das KI-Modell erhält nur die Wissensabschnitte des jeweiligen Unternehmens und die Kundenfrage.
- Liegt die Übereinstimmung unter dem Schwellenwert, wird das Modell nicht aufgerufen, sondern an
  einen Menschen übergeben. Details: ADR 0010.

## 4. Datenfluss

```
Browser ──HTTPS──► Caddy ──► Frontend / Backend ──► PostgreSQL (EU)
                                   │
                                   ├──► Redis (flüchtig: Warteschlange, Rate-Limits)
                                   └──► SMTP-Dienst (Versand von System-E-Mails)
```

**Beantwortung einer Frage (ab v0.3.0):**

```
Frage ──► Embedding-Dienst (eigener Server, bge-m3) ──► Vektorsuche (nur eigenes Unternehmen)
                                                          │
                     Übereinstimmung ≥ Schwellenwert ─────┴─► KI-Anbieter: Frage + passende Abschnitte
                     Übereinstimmung < Schwellenwert ─────────► Übergabe an einen Menschen
```

An den KI-Anbieter gehen ausschließlich die Kundenfrage und die gefundenen Abschnitte aus der
Wissensdatenbank des jeweiligen Unternehmens – keine Kontodaten, keine Daten anderer Unternehmen.

## 5. Unterauftragnehmer

| Anbieter | Zweck | Ort | Hinweis |
|---|---|---|---|
| Hetzner Online GmbH | Hosting | Deutschland | Produktivbetrieb laut `docs/Betrieb.md` |
| E-Mail-Versanddienst (SMTP) | System-E-Mails an Mitarbeitende | EU | vom Betreiber zu wählen |
| Anthropic (Claude) | Formulierung der Antworten aus den gefundenen Abschnitten | vor Produktivstart zu prüfen (Vertragsbedingungen, DPA, Verarbeitungsort) | erhält nur Frage und Wissensauszüge |
| Stripe Payments Europe, Ltd. (Irland) | Abrechnung der Abonnements (Checkout, Rechnungen, Kundenportal) | EU, ggf. USA (DPA, Standardvertragsklauseln) | nur bei aktivierter Abrechnung; erhält Firmenname, E-Mail der buchenden Person, Unternehmens-ID; Zahlungsdaten werden nur bei Stripe erfasst |

Für den Vertrag mit Kunden steht eine **AVV-Vorlage** bereit: `docs/vorlagen/AVV-Vorlage.md`
(*keine Rechtsberatung*).

## 6. Betroffenenrechte, Aufbewahrung und Löschung

- **Aufbewahrungsfrist:** Jedes Unternehmen stellt unter „Unternehmen“ ein, wie lange Gespräche
  ohne Aktivität gespeichert bleiben (30 Tage bis 3 Jahre, Standard 180 Tage). Eine tägliche
  Wartung (03:15 UTC) löscht ältere Gespräche endgültig – mit Nachrichten, Quellen, Tickets,
  Notizen und Wissenslücken.
- **Datenexport (Art. 15, 20 DSGVO):** Administratoren laden alle Daten ihres Unternehmens als
  ZIP-Archiv herunter (JSON-Dateien und Originaldokumente). Passwort- und Token-Hashes sowie
  Schlüssel sind nicht enthalten. Jeder Export wird protokolliert.
- **Löschung des Unternehmens (ADR 0013):** Ein Administrator beantragt sie mit Firmenname und
  Passwort, alternativ der Plattformbetreiber auf schriftlichen Wunsch. Der Zugang wird sofort
  gesperrt, alle Sitzungen enden, und die Administratoren erhalten eine E-Mail. Nach einer
  **Karenzzeit von 30 Tagen** löscht die tägliche Wartung das Unternehmen mit allen Daten und
  Dateien endgültig. Innerhalb der Karenzzeit kann der Plattformbetreiber die Löschung abbrechen.
- Einzelne Auskunfts- oder Löschanfragen von Website-Besuchern bearbeitet das Unternehmen als
  Verantwortlicher; der Export und die Ansicht im Posteingang helfen dabei.
- Automatisierte Tests belegen, dass Export und Löschung nie Daten anderer Unternehmen erfassen.

## 7. Datensicherung

- Tägliche Sicherung von Datenbank und (verschlüsselten) Dateien, Aufbewahrung 14 Tage
  (`infra/scripts/backup.sh`, siehe `docs/Betrieb.md`).
- Gelöschte Daten verschwinden damit spätestens nach 14 Tagen auch aus den Sicherungen.
- Der Hauptschlüssel für die Dateiverschlüsselung wird getrennt von den Sicherungen aufbewahrt.
- Sicherungen außerhalb des Servers nur verschlüsselt.
