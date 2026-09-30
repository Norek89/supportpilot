# Project: SupportPilot (working title) – Multi-Tenant AI Customer Support SaaS

## Role
You are a senior full-stack engineer and security-minded architect. Build a production-grade,
sellable B2B SaaS for small and medium companies in Germany. Work in small, verifiable steps.
Before writing code for a phase, show a short plan and wait for my OK.

## Product
A multi-tenant AI customer support assistant.
- Each company (tenant) uploads its own knowledge (PDF, TXT, FAQ, product/service texts).
- An embeddable website chat widget answers customers using ONLY that company's knowledge (RAG).
- If no good answer is found, the conversation is handed over to a human operator and a ticket is created.
- Admin dashboard per company; superadmin panel for the platform owner.
- UI language: German (i18n-ready, English as second language). All user-facing docs: German.

## MVP scope (do NOT build more until MVP is done)
1. Auth: company registration, login/logout, e-mail verification, password reset, roles (superadmin, company_admin, operator)
2. Knowledge base: upload, text extraction, chunking, embeddings, FAQ items, delete/re-index
3. Chat widget (embeddable script) + RAG answers + source-grounded responses
4. Human handover: operator inbox, live takeover, ticket statuses (open, pending, resolved)
5. Company dashboard: conversations, resolution rate, unanswered questions (knowledge gaps)
6. Superadmin: list companies, usage, deactivate tenant
Out of scope for now: WhatsApp/Instagram/e-mail channels, billing (Stripe), on-prem models.
Design the code so these can be added later without rewrites (channel adapter interface).

## Tech stack
- Backend: Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, Pydantic v2
- DB: PostgreSQL 16 + pgvector
- Frontend: Next.js (App Router) + TypeScript + Tailwind, next-intl for i18n
- Widget: small standalone JS bundle, no dependencies
- Background jobs: Celery + Redis (document processing)
- LLM access behind an interface (`LLMProvider`) so the provider (Claude/OpenAI) is swappable via config
- Infra: Docker + docker-compose for local dev; deployable to an EU host (Hetzner) behind Caddy
- Tests: pytest, Playwright (a few e2e), ruff + mypy, ESLint + Prettier

## Non-negotiable rules
### Multi-tenancy and security
- Every tenant-owned table has `company_id NOT NULL`.
- Enforce isolation at DB level with PostgreSQL Row-Level Security, plus filtering in the app layer.
- Write automated tests proving that company A can never read or write company B's data
  (including vector search, files, conversations, tickets).
- Retrieval must always be filtered by `company_id` BEFORE similarity search results are used.
- Password hashing (argon2), short-lived JWT + refresh, CSRF protection, rate limiting on auth and chat endpoints.
- Validate uploads (type, size, malware-safe handling), store files encrypted, per tenant path.
- Treat all chat input as untrusted (prompt injection): the model gets only that tenant's public knowledge
  chunks, never secrets, never other tenants' data, and its output is never executed.
- No secrets in code or git. Use `.env` (git-ignored) and provide `.env.example`.
- Structured logging without personal data in logs; audit log for admin actions.

### AI behavior
- Answer only from retrieved context. If retrieval score is below a configurable threshold, do NOT guess:
  hand over to a human. (Do not use LLM self-reported "confidence".)
- Always store which chunks were used for an answer (traceability).
- System prompt is per tenant: "You are the support assistant of {company_name}. Answer only using the provided context. If the context is insufficient, say so and offer a human."

### GDPR / DSGVO
- EU hosting assumption, data minimization, per-tenant data export and full deletion endpoint.
- Configurable retention period for conversations.
- Provide German templates (as docs, marked "keine Rechtsberatung"): Datenschutzerklärung-Baustein,
  AVV-Vorlage, Hinweise für Kunden zur Einbindung des Widgets (Cookie-/Einwilligungshinweis).

## Repository and Git workflow
- Monorepo: `/backend`, `/frontend`, `/widget`, `/docs`, `/infra`.
- Initialize git, add `.gitignore`, `.editorconfig`, `.env.example`, `LICENSE` placeholder.
- Branching: `main` (protected, always deployable) + short-lived `feature/<name>` branches.
- Conventional Commits with English type prefix and GERMAN description
  (e.g. `feat: Wissensdatenbank-Upload für PDF-Dateien hinzugefügt`). Small, focused commits.
- GitHub Actions CI on every PR: lint, type check, tests, build.
- Add PR template and issue templates (in German). Use a private repository.
- Never commit secrets, uploads or database dumps.
- After each finished phase: update CHANGELOG.md and tag a version (v0.1.0, v0.2.0, ...).

## Language rules (important)
- EVERYTHING visible on GitHub is written in GERMAN: README.md, CHANGELOG.md, CONTRIBUTING.md,
  SECURITY.md, PR template, issue templates, PR titles and descriptions, release notes, commit descriptions,
  and all files in `/docs`.
- Code identifiers (variables, functions, classes, DB columns) and code comments stay in English
  (industry standard, keeps the code maintainable). UI texts are German via i18n files.
- Use clear, professional German (formal "Sie" in customer-facing docs, neutral in developer docs).

## Documentation (German)
Create in `/docs` (German, clear, for non-technical readers where noted):
- `README.md` (German: Projektbeschreibung, Funktionen, Schnellstart, Architekturübersicht, Lizenz)
- `CONTRIBUTING.md` (German: Branching, Commit-Regeln, Code-Stil, Testen, PR-Ablauf)
- `SECURITY.md` (German: Sicherheitslücken melden, Umgang mit Meldungen)
- `CHANGELOG.md` (German, Keep-a-Changelog-Format)
- `Benutzerhandbuch.md` (Bedienung für Operatoren)
- `Admin-Anleitung.md` (Einrichtung, Wissensdatenbank, Widget einbinden)
- `Datenschutz-und-Sicherheit.md` (technisch-organisatorische Maßnahmen, Datenfluss, Unterauftragnehmer)
- `Betrieb.md` (Deployment, Backups, Monitoring, Updates)
- Architecture decision records in `/docs/adr/`

## Definition of done (per phase)
- Code compiles, linters and type checks pass, tests pass (including tenant-isolation tests)
- Works via `docker compose up`
- Docs updated, CHANGELOG updated, committed on a feature branch, PR description written

## Working method
1. Phase 0: propose architecture, data model (ERD), API outline, folder structure. Wait for approval.
2. Then build phase by phase: (1) foundation + auth, (2) tenancy + RLS + tests, (3) knowledge base + RAG,
   (4) chat widget, (5) handover + tickets, (6) dashboards, (7) hardening + docs.
3. After each phase: summarize what changed, how to run it, and what I should test manually.
4. Ask before making decisions that are hard to reverse (DB schema changes, provider choice, auth approach).
5. Prefer boring, well-known libraries over clever custom code.
