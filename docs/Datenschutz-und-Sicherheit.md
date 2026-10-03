# Datenschutz und Sicherheit

Überblick über die technischen und organisatorischen Maßnahmen (TOM), den Datenfluss und
Unterauftragnehmer. *Keine Rechtsberatung.* Das Dokument wird mit jeder Phase fortgeschrieben.

> Stand: Version 0.5.0

## 1. Grundsätze

- **Hosting in der EU** (geplant: Hetzner, Deutschland).
- **Datenminimierung:** Es werden nur Daten erhoben, die für den Betrieb nötig sind.
- **Mandantentrennung** auf Datenbank- und Anwendungsebene (siehe ADR 0002).
- **Keine personenbezogenen Daten in Logs:** Protokolliert werden Ereignisse und technische
  IDs, keine E-Mail-Adressen, Namen, Nachrichteninhalte, Passwörter oder Token.

## 2. Verarbeitete Daten (Stand Phase 1)

| Kategorie | Daten | Zweck | Speicherung |
|---|---|---|---|
| Unternehmen | Name, Kurzname, Sprache | Vertragserfüllung | bis zur Löschung des Mandanten |
| Benutzer | E-Mail, optional Name, Rolle, Passwort-Hash, Zeitpunkte (Bestätigung, letzte Anmeldung) | Zugang, Rechteverwaltung | bis zur Löschung des Kontos |
| Sitzungen | Hash des Refresh-Tokens, Ablauf, Widerruf | sichere Anmeldung | bis Ablauf + Bereinigung |
| Einmal-Token | Hash, Zweck, Ablauf | E-Mail-Bestätigung, Passwort, Einladung | bis Ablauf + Bereinigung |
| Audit-Log | Aktion, Zeitpunkt, handelnde Benutzer-ID, betroffene Objekt-ID | Nachvollziehbarkeit von Admin-Aktionen | gemäß Aufbewahrungsfrist |
| Wissensdokumente | Hochgeladene Dateien (verschlüsselt), Titel, Dateiname, Größe, Prüfsumme | Beantwortung von Kundenfragen | bis zur Löschung durch den Kunden |
| Wissensabschnitte | Textabschnitte und deren Vektoren (Embeddings), FAQ-Einträge | Suche nach passenden Antworten | bis zur Löschung des Dokuments/Eintrags |
| Chat-Unterhaltungen | Nachrichten der Website-Besucher und Antworten, Zeitpunkte, Status, Hash des Besucher-Tokens | Beantwortung von Kundenanfragen | Aufbewahrungsfrist je Unternehmen (automatische Löschung ab v1.0) |
| Antwort-Quellen | verwendete Wissensabschnitte je Antwort (Rang, Übereinstimmung, Titel, Ausschnitt) | Nachvollziehbarkeit der KI-Antworten | wie die Unterhaltung |
| Tickets | Nummer, Betreff (erste Frage des Kunden), Status, Zuständige Person, Zeitpunkte | Bearbeitung übergebener Anfragen | wie die Unterhaltung |
| Interne Notizen | Text der Notiz, Verfasser, Zeitpunkt | Absprachen im Team | wie das Ticket |
| Wissenslücken | unbeantwortete Fragen, Grund, Übereinstimmung | Verbesserung der Wissensdatenbank | wie die Unterhaltung |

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
- Sicherheits-Header (CSP, HSTS, X-Frame-Options, Referrer-Policy).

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

## 5. Unterauftragnehmer (geplant)

| Anbieter | Zweck | Ort | Status |
|---|---|---|---|
| Hetzner Online GmbH | Hosting | Deutschland | geplant |
| E-Mail-Versanddienst (SMTP) | System-E-Mails | EU | Auswahl offen |
| Anthropic (Claude) | Formulierung der Antworten aus den gefundenen Abschnitten | vor Produktivstart zu prüfen (Vertragsbedingungen, DPA, Verarbeitungsort) | eingebunden ab v0.3.0 |

## 6. Betroffenenrechte

Export und vollständige Löschung aller Daten eines Unternehmens sowie eine konfigurierbare
Aufbewahrungsfrist für Gespräche werden in den folgenden Phasen umgesetzt. Die Löschung eines
Unternehmens entfernt über Fremdschlüssel-Kaskaden alle zugehörigen Daten.
