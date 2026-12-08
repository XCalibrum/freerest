# R16 — amqp_wire

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (freerest jako prawdziwy broker RabbitMQ)

## (a) Cel
Testowana aplikacja łączy się zwykłym klientem AMQP (`amqp://guest:guest@host:5672/`) bezpośrednio z freerest.
Protokół to nowe wejście do symulacji `queues`: te same kolejki, exchange, bindingi, DLX, TTL, limity, stany awarii, log w UI.

## (b) Kontrakt
- **provides:** `AmqpWireServer`, `start_amqp(bind_host, port, advertised_host, user, password, retry_for=0)`, `stop_amqp()`, `amqp_status()`.
- **requires:** R12 (`create_queue`, `ensure_exchange`, `create_binding`, `publish_to_exchange`, `consume`, `ack`, `nack`, `purge`, …), R01.

## (c) Jak działa
1. `codec.py`: ramki, typy pól (tablice w wariancie RabbitMQ), metody z polami bitowymi, nagłówek treści (14 właściwości).
2. `connection.py`: handshake (PLAIN/AMQPLAIN, `FREEREST_AMQP_USER/PASSWORD`), tune, heartbeaty, składanie publikacji
   (metoda + nagłówek + treść), pętla dostarczania (prefetch per konsument, budzenie po publikacji/ack, odpytywanie co 100 ms
   dla zapisów z HTTP), zamknięcie kanału/połączenia → niepotwierdzone wracają (requeue), kolejki exclusive znikają.
3. `methods.py`: obsługa metod; `ops.py`: operacje na bazie i błędy kanału jak w RabbitMQ (404/403/406).
4. Deklaracja istniejącej kolejki: sprawdzane są tylko argumenty podane przez klienta (kolejki freerest mają np. DLX,
   którego klient nie zna). Argumenty `x-*` spoza symulacji są pomijane. Treść: JSON jak w UI, tekst/binaria bez zmian.

## (d) Granice
- Bez transakcji (`tx.*`), wiązań exchange→exchange, domyślnych `amq.*` (poza domyślnym exchange ""), wielu vhostów,
  TLS. Stan `paused` = brak dostarczeń (publikacje czekają), `unavailable` = publikacja odrzucona (`basic.nack` w trybie confirm).

## (e) Testy
- [x] `tests/test_codec.py`, `tests/test_aio_pika.py` (deklaracje, topic exchange, priorytety, DLQ z `x-death`, requeue,
  błędy 404/406, zły login, pauza), `tests/test_pika.py` (confirms, mandatory → return, exclusive, basic.get).

## (f) Referencje
- docs/ARCHITECTURE.md D29; specyfikacja AMQP 0-9-1 + errata RabbitMQ (typy pól tablic).
