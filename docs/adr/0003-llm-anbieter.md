# ADR 0003: Claude als KI-Anbieter hinter `LLMProvider`

- **Status:** Umgesetzt in v0.3.0 (Details zur Antwortentscheidung: ADR 0010)

## Kontext

Die Antworten müssen auf Deutsch hochwertig, streng am Kontext orientiert und kostengünstig
sein. Der Anbieter soll ohne Umbau wechselbar bleiben (Preis, Verfügbarkeit, Datenschutz).

## Entscheidung

- Alle Aufrufe laufen über eine Schnittstelle `LLMProvider` (Auswahl per Konfiguration).
- Erste Implementierung: **Anthropic Claude**. Standardmodell *Claude Haiku 4.5* (Kosten),
  pro Unternehmen umstellbar auf *Claude Sonnet 5.5*.
- Eine OpenAI-Implementierung kann jederzeit ergänzt werden.
- Vor dem Produktivstart werden die vertraglichen Bedingungen zur Datenverarbeitung in der EU
  (AVV/DPA, Speicherort, keine Nutzung zum Training) geprüft und in
  `docs/Datenschutz-und-Sicherheit.md` dokumentiert.

## Konsequenzen

- Das Modell erhält nur die öffentlichen Wissensausschnitte des jeweiligen Unternehmens und die
  Kundenfrage – keine Geheimnisse, keine Daten anderer Mandanten, keine Werkzeuge.
- Ob geantwortet wird, entscheidet der **Retrieval-Score** (konfigurierbarer Schwellenwert),
  nicht eine vom Modell selbst angegebene „Sicherheit“.
