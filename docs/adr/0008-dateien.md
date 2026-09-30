# ADR 0008: Verschlüsselte Dateiablage und Virenscan

- **Status:** Umgesetzt in v0.3.0. Zusätzlich wird der Speicherort (Unternehmen + Dokument) als
  „Associated Data“ in die Verschlüsselung eingebunden: Eine an einen anderen Ort kopierte Datei
  lässt sich nicht entschlüsseln. Ohne erfolgreichen Virenscan wird keine Datei angenommen
  („fail closed“).

## Kontext

Unternehmen laden vertrauliche Dokumente hoch. Hochgeladene Dateien sind zugleich ein
Angriffsvektor.

## Entscheidung

1. Prüfung von Dateityp (anhand des Inhalts, nicht der Endung) und Größe.
2. Virenscan mit ClamAV (eigener Container).
3. Verschlüsselung auf Anwendungsebene mit AES-256-GCM. Jedes Unternehmen hat einen eigenen
   Datenschlüssel, der mit einem Hauptschlüssel aus der Umgebung (`.env`) verschlüsselt ist.
4. Ablage unter `/<company_id>/<document_id>` mit zufälligem Namen; der Originalname steht nur in
   der Datenbank.
5. Speicher hinter `StorageBackend`: lokal im MVP, später S3-kompatibel (z. B. Hetzner Object
   Storage).

## Konsequenzen

- Wer nur Zugriff auf den Speicher hat, kann keine Inhalte lesen.
- Das Löschen eines Unternehmens kann durch Vernichten seines Datenschlüssels zusätzlich
  kryptografisch abgesichert werden.
- Der Hauptschlüssel muss sicher gesichert werden; ohne ihn sind Dateien unwiederbringlich.
