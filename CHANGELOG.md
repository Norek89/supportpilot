# Änderungsprotokoll

Alle nennenswerten Änderungen an diesem Projekt werden in dieser Datei dokumentiert.

Das Format basiert auf [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
und dieses Projekt folgt [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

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

[Unveröffentlicht]: https://github.com/Norek89/supportpilot/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Norek89/supportpilot/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Norek89/supportpilot/releases/tag/v0.1.0
