# Datenschutz und Sicherheit

Überblick über die technischen und organisatorischen Maßnahmen (TOM), den Datenfluss und
Unterauftragnehmer. *Keine Rechtsberatung.* Das Dokument wird mit jeder Phase fortgeschrieben.

> Stand: Version 0.2.0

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
- Nachschlagen vor dem Login nur über eng begrenzte Datenbankfunktionen, die ausschließlich eine
  Unternehmens-ID zurückgeben.
- Automatisierte Nachweise (Isolationstests) in jedem CI-Lauf; siehe `docs/Testberichte/`.

**Integrität und Nachvollziehbarkeit**
- Audit-Log für administrative Aktionen, für die Anwendung nur anfügbar.
- Sicherheits-Header (CSP, HSTS, X-Frame-Options, Referrer-Policy).

**Verschlüsselung**
- Transport: ausschließlich HTTPS (TLS über Caddy).
- Dateien: AES-256-GCM mit mandantenbezogenem Schlüssel (ab Phase 3).

## 4. Datenfluss

```
Browser ──HTTPS──► Caddy ──► Frontend / Backend ──► PostgreSQL (EU)
                                   │
                                   ├──► Redis (flüchtig: Warteschlange, Rate-Limits)
                                   └──► SMTP-Dienst (Versand von System-E-Mails)
```

Ab Phase 3 kommt hinzu: Übermittlung der relevanten Wissensausschnitte und der Kundenfrage an
den KI-Anbieter (siehe Abschnitt 5). Embeddings werden auf dem eigenen Server berechnet.

## 5. Unterauftragnehmer (geplant)

| Anbieter | Zweck | Ort | Status |
|---|---|---|---|
| Hetzner Online GmbH | Hosting | Deutschland | geplant |
| E-Mail-Versanddienst (SMTP) | System-E-Mails | EU | Auswahl offen |
| Anthropic (Claude) | Formulierung der Antworten | zu prüfen (EU-Verarbeitung/AVV) | ab Phase 3 |

## 6. Betroffenenrechte

Export und vollständige Löschung aller Daten eines Unternehmens sowie eine konfigurierbare
Aufbewahrungsfrist für Gespräche werden in den folgenden Phasen umgesetzt. Die Löschung eines
Unternehmens entfernt über Fremdschlüssel-Kaskaden alle zugehörigen Daten.
