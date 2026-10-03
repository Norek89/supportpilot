# ADR 0013: Aufbewahrungsfrist, Datenexport und Löschung mit Karenzzeit

- **Status:** Angenommen (2026-10-03), umgesetzt in v1.0.0

## Kontext

Die DSGVO verlangt Speicherbegrenzung (Art. 5 Abs. 1 lit. e), Datenübertragbarkeit (Art. 20) und
die vollständige Löschung der Kundendaten nach Vertragsende (Art. 28 Abs. 3 lit. g). Eine
versehentliche oder böswillige Löschung eines ganzen Unternehmens ist zugleich das folgenschwerste
mögliche Ereignis für einen Kunden.

## Entscheidung

- **Aufbewahrungsfrist je Unternehmen** (`companies.retention_days`, 30–3650 Tage, in der
  Oberfläche 30 Tage bis 3 Jahre, Standard 180):
  - Gespräche, deren letzte Nachricht älter ist, werden gelöscht. Nachrichten, Quellen, Tickets,
    Notizen und Wissenslücken werden per Fremdschlüssel-Kaskade mitgelöscht.
  - Maßgeblich ist die letzte Aktivität, nicht der Beginn: Ein laufendes Gespräch verschwindet nie
    mitten in der Bearbeitung.
- **Tägliche Wartung** um 03:15 UTC (Celery Beat im eigenen Container `scheduler`, Ausführung im
  Worker, manuell `python -m app.cli run-maintenance`):
  - Aufbewahrungsfristen anwenden;
  - abgelaufene Tokens entfernen;
  - fällige Unternehmenslöschungen ausführen.

  Sie läuft über die Rolle `app_platform`, weil sie alle Unternehmen betrifft, und protokolliert
  nur Anzahlen und IDs.
- **Datenexport** als ZIP-Archiv:
  - Das Archiv wird in der Mandantensitzung erzeugt; RLS garantiert, dass nur das eigene
    Unternehmen gelesen wird.
  - Inhalt: JSON-Dateien und die entschlüsselten Originaldokumente.
  - Bewusst ausgelassen sind Passwort- und Token-Hashes, Schlüssel und abgeleitete Daten
    (Embeddings).
  - Nur für Administratoren, begrenzt auf 5 Exporte pro Stunde, protokolliert.
- **Löschung mit 30 Tagen Karenzzeit** (vom Produktverantwortlichen gewählt) statt sofortiger
  Löschung:
  - Beantragen können sie ein Administrator (Bestätigung durch Firmenname und Passwort) oder der
    Superadmin.
  - Sofort: Status `deactivated`, alle Refresh-Tokens widerrufen, E-Mail an alle
    Administratoren mit Löschdatum.
  - Die Spalte `companies.deletion_scheduled_for` hält den Zeitpunkt fest.
  - Abbrechen kann nur der Superadmin („Entsperren“ hebt die geplante Löschung auf), da der
    Kunde gesperrt ist.
  - Nach Ablauf entfernt die Wartung zuerst die Dateien, dann die Unternehmenszeile; alle
    Mandantentabellen folgen per Kaskade.
  - Das Plattform-Audit-Log behält einen Eintrag `platform.company_purged` ohne Personenbezug.

## Konsequenzen

- Ein gestohlenes Admin-Konto oder ein Fehlklick führt nicht zu sofortigem Datenverlust.
- Bis zur endgültigen Löschung bleiben die Daten bis zu 30 Tage (plus 14 Tage in Sicherungen)
  bestehen. Das ist in AVV-Vorlage und Datenschutzdokumentation offen beschrieben.
- Tests belegen:
  - nach der Löschung keine Zeile mit der `company_id` in irgendeiner Tabelle, und die Dateien
    sind entfernt;
  - das andere Unternehmen bleibt unverändert;
  - der Export enthält nie Daten anderer Unternehmen.
