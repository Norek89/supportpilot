# SupportPilot

KI-gestützter Kundensupport-Assistent als mandantenfähige B2B-SaaS für kleine und mittlere
Unternehmen in Deutschland. *(Arbeitstitel)*

Jedes Unternehmen lädt sein eigenes Wissen hoch (PDF, Texte, FAQ). Ein Chat-Widget auf der
Unternehmenswebsite beantwortet Kundenfragen **ausschließlich** auf Basis dieses Wissens.
Findet das System keine ausreichend sichere Antwort, übergibt es das Gespräch an einen Menschen
und legt ein Ticket an – es wird nicht geraten.

> **Status:** Version 1.3 – alle MVP-Funktionen, Abrechnung, neues Design sowie Suche und Benachrichtigungen sind umgesetzt und getestet.
> Siehe [CHANGELOG.md](CHANGELOG.md) und die [Testberichte](docs/Testberichte/).

## Funktionen

| Bereich | Umfang (MVP) | Status |
|---|---|---|
| Konten | Firmenregistrierung, Anmeldung, E-Mail-Bestätigung, Passwort zurücksetzen, Rollen, Team-Einladungen | ✅ Phase 1 |
| Mandantentrennung | PostgreSQL Row-Level Security + Tests zur Datenisolation | ✅ Phase 2 |
| Wissensdatenbank | Upload, Virenscan, Verschlüsselung, Textextraktion, Embeddings, FAQ, Antworttest | ✅ Phase 3 |
| Chat-Widget | Einbettbares Skript ohne Abhängigkeiten, quellenbasierte Antworten, Live-Updates, keine Cookies | ✅ Phase 4 |
| Übergabe an Menschen | Live-Posteingang, Übernahme, Antworten in Echtzeit, Tickets mit Notizen, Wissenslücken | ✅ Phase 5 |
| Dashboards | Kennzahlen, Lösungsquote, Tagesverlauf, Wissenslücken als FAQ beantworten; Superadmin: Unternehmen, Nutzung, Sperren | ✅ Phase 6 |
| DSGVO und Betrieb | Aufbewahrungsfrist mit automatischer Löschung, Datenexport, Löschung mit 30 Tagen Karenzzeit, strenge CSP, Produktivbetrieb mit HTTPS, Sicherung und Wiederherstellung | ✅ Phase 7 |
| Abrechnung | 14 Tage Testphase, Tarife mit Grenzen, Stripe Checkout und Kundenportal, signierte Webhooks | ✅ Phase 8 |
| Design | Modernes Designsystem, Dunkelmodus, Navigation mit Icons, Posteingang im Chat-Stil | ✅ Phase 9 |
| Suche und Benachrichtigungen | Suche über Gespräche, Tickets und Wissen (Strg+K), Benachrichtigungsglocke | ✅ Phase 10 |

## Schnellstart (Docker)

Voraussetzungen: Docker Desktop (bzw. Docker Engine mit Compose v2), Git.

```bash
cp .env.example .env            # Platzhalter "change-me…" ersetzen, STORAGE_MASTER_KEY erzeugen!
docker compose -f infra/docker-compose.yml --env-file .env up --build
```

| Dienst | Adresse |
|---|---|
| Web-App | http://localhost:8080 |
| API-Dokumentation (nur Entwicklung) | http://localhost:8080/api/docs |
| Mailpit (fängt alle E-Mails ab) | http://localhost:8025 |

Superadmin (Plattformbetreiber) anlegen:

```bash
docker compose -f infra/docker-compose.yml --env-file .env exec backend \
  python -m app.cli create-superadmin --email admin@example.de
```

Die Plattform-Administration ist unter http://localhost:8080/platform/login erreichbar.

> Der erste Start lädt das Embedding-Modell (~2 GB) und die Virensignaturen. Für einen schnellen
> Start ohne diese Dienste (nur Entwicklung): `COMPOSE_PROFILES=` sowie
> `EMBEDDING_PROVIDER=fake`, `LLM_PROVIDER=fake`, `CLAMAV_ENABLED=false` setzen.

Entwicklung ohne Docker, Tests und Code-Stil: siehe [CONTRIBUTING.md](CONTRIBUTING.md).

## Architekturüberblick

```
Browser / Kundenwebsite
        │ HTTPS
        ▼
     Caddy ──► Frontend (Next.js, Deutsch/Englisch)
        │
        └─/api─► Backend (FastAPI) ──► PostgreSQL 16 + pgvector (Row-Level Security)
                    │                   Redis (Warteschlange, Rate-Limits)
                    ▼
               Celery-Worker (E-Mails, Dokumentverarbeitung, tägliche Wartung)
                    │
                    ├─► Embedding-Dienst (bge-m3, eigener Server)
                    ├─► ClamAV (Virenscan)
                    └─► Claude (Antworten nur aus gefundenen Abschnitten)
```

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2
- **Frontend:** Next.js 16 (App Router), TypeScript, Tailwind CSS, next-intl
- **Widget:** eigenständiges TypeScript-Bundle ohne Abhängigkeiten (~13 KB), Shadow DOM
- **KI:** austauschbar hinter einer `LLMProvider`-Schnittstelle (Claude als Standard)

Architekturentscheidungen sind in [`docs/adr/`](docs/adr/) dokumentiert.

## Repository-Struktur

```
backend/    FastAPI-Anwendung, Migrationen, Tests
frontend/   Next.js-Anwendung (Admin-, Operator- und Plattformoberfläche)
widget/     Chat-Widget für Kunden-Websites
infra/      docker-compose (lokal + Produktion), Caddy, Datenbank-Init, Sicherungsskripte
docs/       Handbücher, Betrieb, Datenschutz, ADRs
```

## Dokumentation

- [Admin-Anleitung](docs/Admin-Anleitung.md) – Einrichtung für Unternehmen
- [Benutzerhandbuch](docs/Benutzerhandbuch.md) – für Operatoren
- [Datenschutz und Sicherheit](docs/Datenschutz-und-Sicherheit.md)
- [Betrieb](docs/Betrieb.md) – Produktivbetrieb auf Hetzner, Sicherung, Wartung, Updates, Überwachung
- [Vorlagen: Widget-Einbindung, Datenschutzerklärung, AVV](docs/vorlagen/) – *keine Rechtsberatung*
- [Testberichte](docs/Testberichte/) – alle Testergebnisse je Version
- [Sicherheitslücken melden](SECURITY.md)

## Lizenz

Proprietär – alle Rechte vorbehalten. Siehe [LICENSE](LICENSE).
