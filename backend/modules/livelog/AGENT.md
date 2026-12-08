# R21 — livelog

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy

## (a) Cel
Strumień na żywo wbudowanych brokerów: publikacje na tematy Kafki i kolejki RabbitMQ oraz zdarzenia samych brokerów (połączenia, metody protokołu, grupy, błędy).

## (b) Kontrakt
- **provides:** `feed` (`LiveFeed`: `record`, `record_log`, `snapshot`, `subscribe`, `clear`), słuchacze `on_event`, `on_message`, `install()` (handler `logging`),
  API `GET /api/live?after=&limit=`, `GET /api/live/stream` (SSE, `Last-Event-ID`), `DELETE /api/live`.
- **requires:** R03 (current_user), `app/core/brokerlog.py` (loggery brokerów). Słuchacze i `install()` woła `app/wiring.py`.

## (c) Jak działa
1. Słuchacz dostaje widok rekordu po zapisie (każde źródło: HTTP, natywny klient Kafki/AMQP, generator, łącznik, endpoint).
2. Wpis: `seq` (rosnący), `at`, `broker` (`kafka|rabbit`), `channel`, payload, nagłówki, źródło; Kafka: klucz, partycja, offset; Rabbit: exchange, klucz routingu.
3. Zdarzenia brokera: `brokerlog.note(...)` w kafka_wire, amqp_wire i queues → `FeedHandler` → wpis `kind: "log"`.
   DEBUG = rutyna protokołu (Fetch, Heartbeat, Metadata, ack, deliver), INFO = zdarzenie, WARNING/ERROR = problem.
4. Bufory w pamięci: komunikaty 500, zdarzenia 1000, DEBUG 500; restart je czyści (trwałe logi mają tematy i kolejki).
5. SSE: najpierw zaległe wpisy `seq > after|Last-Event-ID`, potem nowe; komentarz keepalive co 15 s.

## (d) Granice — czego moduł NIE robi
- Nie zapisuje do bazy, nie pokazuje rekordów wstrzymanych (`held`) — trafią po wznowieniu tylko do logu kanału.
- Nie śledzi konsumpcji przez HTTP API kanałów (`/consume`, `/ack`) — tylko klientów natywnych protokołów.

## (e) Kryteria akceptacji i testy
- [x] publikacja na temat i do kolejki widoczna w migawce, `after`, czyszczenie
- [x] SSE: zaległe, nowe, keepalive, odpięcie subskrybenta po rozłączeniu
- [x] prawdziwe klienty: aio-pika (połączenie, declare, consume, nack, martwy komunikat, odmowa logowania),
  aiokafka (połączenie z client.id, JoinGroup/SyncGroup/LeaveGroup, Fetch jako DEBUG)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/livelog`
