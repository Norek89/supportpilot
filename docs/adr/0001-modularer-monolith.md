# ADR 0001: Modularer Monolith

- **Status:** Angenommen (2026-09-30)

## Kontext

SupportPilot wird von einem kleinen Team entwickelt und betrieben. Die Fachbereiche
(Authentifizierung, Wissensdatenbank, RAG, Chat, Übergabe, Dashboards, Plattform) sind klar
abgrenzbar, teilen aber dieselben Daten und Mandantenregeln.

## Entscheidung

Das Backend ist **ein** deploybares FastAPI-Programm mit klar getrennten Modulen unter
`backend/app/modules/<bereich>/` (jeweils `models`, `schemas`, `service`, `router`).
Lang laufende Aufgaben (E-Mail, später Dokumentverarbeitung) laufen in einem Celery-Worker, der
denselben Code nutzt. Austauschbare Infrastruktur liegt hinter Schnittstellen
(`LLMProvider`, `EmbeddingProvider`, `StorageBackend`, `ChannelAdapter`, `Mailer`).

## Konsequenzen

- Einfacher Betrieb, eine Datenbank, eine Transaktionsgrenze, geringe Kosten.
- Module dürfen nur über Services kommunizieren, nicht über fremde Tabellen „quer“ zugreifen.
- Ein späteres Herauslösen einzelner Module (z. B. Chat-Gateway) bleibt möglich.
- Neue Kanäle (E-Mail, WhatsApp) werden als `ChannelAdapter` ergänzt, ohne Kernlogik umzubauen.
