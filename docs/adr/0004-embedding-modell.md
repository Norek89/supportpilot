# ADR 0004: Selbst gehostetes Embedding-Modell bge-m3

- **Status:** Umgesetzt in v0.3.0 – Bereitstellung über Hugging Face *text-embeddings-inference*
  (`ghcr.io/huggingface/text-embeddings-inference:cpu-1.9`), Vektoren normalisiert, HNSW-Index
  (Kosinus) in pgvector

## Kontext

Für die semantische Suche werden alle Wissenstexte und Kundenfragen in Vektoren umgewandelt.
Die Wahl legt die Vektordimension im Datenbankschema fest; ein Wechsel erfordert eine
vollständige Neuindexierung.

## Entscheidung

Wir verwenden **BAAI/bge-m3** (mehrsprachig, stark auf Deutsch, 1024 Dimensionen),
**selbst gehostet** auf dem EU-Server hinter der Schnittstelle `EmbeddingProvider`.

## Begründung

- Kundentexte und -fragen verlassen für die Suche nicht die eigene Infrastruktur – ein starkes
  Argument gegenüber datenschutzbewussten deutschen Kunden.
- Keine laufenden Kosten pro Token, keine Abhängigkeit von einem Drittanbieter für die Suche.

## Konsequenzen

- Höherer Ressourcenbedarf (ca. 4–8 GB RAM für den Embedding-Dienst, CPU-Betrieb möglich).
- Jeder Chunk speichert `embedding_model`; ein Modellwechsel erfolgt über einen
  Re-Index-Job pro Mandant.
- Alternative (dokumentiert, nicht gewählt): gehostete Embeddings (z. B. OpenAI
  `text-embedding-3-small`, 1536 Dimensionen) – einfacher, aber Datenübermittlung an Dritte.
