# Architekturentscheidungen (ADR)

Jede wesentliche, schwer umkehrbare Entscheidung wird als kurzes Dokument festgehalten:
**Kontext → Entscheidung → Konsequenzen**. Überholte Entscheidungen werden nicht gelöscht,
sondern als „Ersetzt durch ADR-xxxx“ markiert.

| Nr. | Titel | Status |
|---|---|---|
| [0001](0001-modularer-monolith.md) | Modularer Monolith | Angenommen |
| [0002](0002-mandantentrennung.md) | Mandantentrennung mit Row-Level Security und getrennten DB-Rollen | Umgesetzt (v0.2.0) |
| [0003](0003-llm-anbieter.md) | Claude als KI-Anbieter hinter `LLMProvider` | Umgesetzt (v0.3.0) |
| [0004](0004-embedding-modell.md) | Selbst gehostetes Embedding-Modell bge-m3 | Umgesetzt (v0.3.0) |
| [0005](0005-authentifizierung.md) | Kurzlebige JWT und rotierende Refresh-Token in httpOnly-Cookies | Angenommen |
| [0006](0006-plattform-administration.md) | Getrennte Plattform-Administration | Umgesetzt (v0.6.0) |
| [0007](0007-echtzeit-sse.md) | Echtzeit per Server-Sent Events | Umgesetzt (v0.4.0) |
| [0008](0008-dateien.md) | Verschlüsselte Dateiablage und Virenscan | Umgesetzt (v0.3.0) |
| [0009](0009-ids-und-konten.md) | UUIDs, E-Mail-Normalisierung, ein Konto pro Adresse | Angenommen |
| [0010](0010-antwortentscheidung-und-prompt-schutz.md) | Antwortentscheidung, Quellenbindung und Schutz vor Prompt-Injection | Umgesetzt (v0.3.0) |
| [0011](0011-widget-sicherheitsmodell.md) | Sicherheits- und Datenschutzmodell des Chat-Widgets | Umgesetzt (v0.4.0) |
| [0012](0012-kennzahlen-aus-vorhandenen-daten.md) | Dashboard-Kennzahlen aus vorhandenen Daten berechnen | Umgesetzt (v0.6.0) |
| [0013](0013-aufbewahrung-export-loeschung.md) | Aufbewahrungsfrist, Datenexport und Löschung mit Karenzzeit | Umgesetzt (v1.0.0) |
| [0014](0014-content-security-policy.md) | Content Security Policy mit Nonce je Anfrage | Umgesetzt (v1.0.0) |
| [0015](0015-abrechnung-stripe.md) | Abrechnung mit Stripe, Testphase und Tarifgrenzen | Umgesetzt (v1.1.0) |
| [0016](0016-designsystem-und-dunkelmodus.md) | Designsystem mit Dunkelmodus | Umgesetzt (v1.2.0) |
