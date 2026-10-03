# ADR 0007: Echtzeit per Server-Sent Events

- **Status:** Umgesetzt für das Widget in v0.4.0 (per `fetch`-Stream, damit das Besucher-Token
  im Header statt in der URL übertragen wird); Operator-Posteingang in v0.5.0 (EventSource,
  Sitzungs-Cookie derselben Herkunft, Kanal je Unternehmen `inbox:<company_id>`)

## Kontext

Chat-Widget und Operator-Posteingang benötigen Live-Updates (neue Nachrichten, Übernahme durch
einen Menschen).

## Entscheidung

- Senden: normale `POST`-Anfragen.
- Empfangen: **Server-Sent Events** (SSE).
- Verteilung zwischen mehreren Backend-Instanzen über Redis Pub/Sub.

## Begründung

SSE ist einfacher als WebSockets, funktioniert problemlos über HTTP/2 hinter Caddy, verbindet
sich automatisch neu und genügt für Chat, da Nachrichten vom Client ohnehin per HTTP gesendet
werden.

## Konsequenzen

- Pro offenem Chat bzw. Posteingang eine langlebige HTTP-Verbindung; Uvicorn-Worker und
  Timeouts im Proxy werden entsprechend konfiguriert.
