# ADR 0012: Dashboard-Kennzahlen aus vorhandenen Daten berechnen

- **Status:** Angenommen (2026-10-03)

## Kontext

Das Dashboard zeigt je Unternehmen Gespräche, die Lösungsquote, die erste Antwortzeit des Teams
und Wissenslücken. Die Werte könnten entweder beim Lesen aus den vorhandenen Tabellen berechnet
oder beim Schreiben in eigenen Zähler- bzw. Statistiktabellen mitgeführt werden.

## Entscheidung

- Alle Kennzahlen werden **beim Lesen** aus den vorhandenen Daten berechnet; es gibt keine
  zusätzlichen Zähler oder Statistiktabellen und keine Schemaänderung.
- **Übergeben** heißt, dass das Gespräch ein Ticket hat. Ein Ticket entsteht bei jeder Übergabe und
  Übernahme, je Gespräch genau eines. **Automatisch gelöst** heißt, dass das Gespräch kein Ticket hat.
  Die **Lösungsquote** ist der Anteil der automatisch gelösten Gespräche, bezogen auf die im Zeitraum
  begonnenen Gespräche.
- **Erste Antwort des Teams:** Median der Zeit von der Ticketerstellung bis zur ersten
  Operator-Nachricht, ermittelt über die Tickets des Zeitraums.
- **Tagesgrenzen** in deutscher Ortszeit (`Europe/Berlin`).
- **Wissenslücken** werden über einen normalisierten Wortlaut gruppiert: Kleinschreibung,
  Leer- und Satzzeichen zusammengefasst. „Erledigt“ gilt für die ganze Gruppe. Wird eine Frage
  später erneut gestellt, entsteht eine neue offene Lücke.
- Abfragen laufen in der Mandantensitzung (RLS) und filtern zusätzlich ausdrücklich nach
  `company_id` (zwei Schutzschichten, wie überall).

## Konsequenzen

- Keine Inkonsistenzen zwischen Zählern und Daten, keine Migration, kein Hintergrundjob.
- Die Abfragen nutzen vorhandene Indizes (`company_id`, Zeitstempel). Für die Datenmengen
  kleiner und mittlerer Unternehmen genügt das. Wird es später zu langsam, kann eine
  materialisierte Sicht ergänzt werden, ohne die API zu ändern.
- Gelöschte Gespräche (Aufbewahrungsfrist, Phase 7) fallen automatisch aus der Statistik.
- Die Gruppierung ist bewusst einfach und vorhersagbar. Eine semantische Gruppierung
  per Embeddings wäre möglich, ist aber nicht Teil des MVP.
