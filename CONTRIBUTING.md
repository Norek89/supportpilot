# Mitwirken an SupportPilot

## Branching

- `main` ist geschützt und jederzeit auslieferbar.
- Neue Arbeit erfolgt auf kurzlebigen Branches: `feature/<name>`, `fix/<name>`, `docs/<name>`.
- Änderungen gelangen ausschließlich per Pull Request nach `main`.

## Commit-Regeln

Wir verwenden [Conventional Commits](https://www.conventionalcommits.org/) mit **englischem
Typ-Präfix** und **deutscher Beschreibung**:

```
feat: Wissensdatenbank-Upload für PDF-Dateien hinzugefügt
fix: Ablauf des Refresh-Tokens korrekt behandelt
docs: Betriebshandbuch um Backup-Abschnitt ergänzt
```

Erlaubte Typen: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build`, `perf`, `security`.
Commits sind klein und fachlich abgeschlossen.

## Sprache

- Code, Bezeichner und Code-Kommentare: **Englisch**.
- Alles, was auf GitHub sichtbar ist (README, Dokumentation, Commit-Beschreibungen, PRs, Issues,
  Release Notes): **Deutsch**.
- Texte der Benutzeroberfläche: über i18n-Dateien (`frontend/messages/de.json`, `en.json`).

## Lokale Entwicklung

### Backend

Voraussetzungen: Python 3.12, [uv](https://docs.astral.sh/uv/), PostgreSQL 16 (z. B. per Docker).

```bash
cd backend
uv sync                                    # Abhängigkeiten inkl. Entwicklungswerkzeuge
uv run alembic upgrade head                # benötigt DATABASE_MIGRATION_URL
uv run uvicorn app.main:create_app --factory --reload
```

### Frontend

Voraussetzungen: Node.js ≥ 20.9.

```bash
cd frontend
npm ci
npm run dev        # http://localhost:3000, /api wird an http://localhost:8000 weitergeleitet
```

Setzen Sie im Backend `FRONTEND_URL=http://localhost:3000`, wenn Sie das Frontend so starten.

## Code-Stil und Prüfungen

| Bereich | Werkzeug | Befehl |
|---|---|---|
| Backend Lint | ruff | `uv run ruff check .` |
| Backend Format | ruff | `uv run ruff format .` |
| Backend Typen | mypy (strict) | `uv run mypy app tests` |
| Frontend Lint | ESLint | `npm run lint` |
| Frontend Format | Prettier | `npm run format` |
| Frontend Typen | TypeScript | `npm run typecheck` |

## Testen

**Backend** – die Tests laufen gegen eine echte PostgreSQL-Datenbank:

```bash
export TEST_DATABASE_URL=postgresql+asyncpg://app_user:<pw>@localhost:5432/supportpilot_test
export TEST_DATABASE_PLATFORM_URL=postgresql+asyncpg://app_platform:<pw>@localhost:5432/supportpilot_test
export TEST_DATABASE_MIGRATION_URL=postgresql+asyncpg://supportpilot_owner:<pw>@localhost:5432/supportpilot_test
uv run pytest
```

Die Rollen `app_user` und `app_platform` müssen existieren (siehe `infra/postgres/init/10-roles.sh`).

**End-to-End** – gegen einen laufenden Stack:

```bash
cd frontend
npx playwright install chromium
E2E_BASE_URL=http://localhost:8080 MAILPIT_URL=http://localhost:8025 npm run test:e2e
```

Neue Funktionen benötigen Tests. Alles, was Mandantendaten berührt, benötigt zusätzlich einen
Test, der die **Trennung zwischen Unternehmen** nachweist.

## Datenbankmigrationen

```bash
uv run alembic revision --autogenerate -m "kurze beschreibung"
```

Generierte Migrationen immer prüfen und ggf. von Hand anpassen (Berechtigungen, RLS-Richtlinien).

**Neue Mandantentabelle?** Sie braucht `company_id NOT NULL` (über `TenantMixin`), in derselben
Migration `ENABLE`/`FORCE ROW LEVEL SECURITY`, die Richtlinie `tenant_isolation` sowie die
Rechte für `app_user`/`app_platform`. Außerdem muss sie in `TENANT_TABLES` der
Isolationstests ergänzt werden – die Katalogtests in `tests/isolation/` schlagen sonst fehl.
`uv run alembic check` muss nach jeder Änderung „No new upgrade operations detected“ melden.

## Pull-Request-Ablauf

1. Branch von `main` erstellen.
2. Änderungen mit Tests umsetzen; alle Prüfungen lokal ausführen.
3. PR mit deutscher Beschreibung anhand der Vorlage eröffnen.
4. Die CI (Lint, Typen, Tests, Build, E2E) muss grün sein.
5. Review abwarten, dann per **Merge-Commit** zusammenführen (die kleinen, fachlichen Commits
   bleiben so in der Historie erhalten).

## Geheimnisse

Niemals Zugangsdaten, `.env`-Dateien, Uploads oder Datenbank-Dumps committen. Neue
Konfigurationswerte werden mit Platzhalter in `.env.example` dokumentiert.
