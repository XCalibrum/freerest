# R12 — queues

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 1.5.0 · **Źródło:** nowy (W7: Rabbit jak prawdziwy broker)

## (a) Cel
RabbitMQ w mocku zachowuje się jak prawdziwy broker: kolejki z argumentami, exchange z bindingami,
konsumpcja z ack/nack, dead-lettering z `x-death`, replay i purge. Kolejka należy do systemu.

## (b) Kontrakt
- **provides:** `QueueDef`, `ExchangeDef`, `BindingDef`, `QueueMessage`, `QueueConsumer`; definicje: `create_queue`, `configure_queue`,
  `update_queue`, `delete_queue`, `get_queue`, `get_queue_by_slug`, `list_queues`, `ensure_exchange`, `get_exchange`, `list_exchanges`,
  `delete_exchange`, `create_binding`, `list_bindings`, `delete_binding`, `create_dlq`, `unassign_queue_system`, `rename_queue_system`;
  broker: `publish_message`, `publish_to_exchange`, `dead_letter`, `release_held`, `consume`, `ack`, `nack`, `stats`, `replay`, `purge`,
  `queue_messages`; routing: `binding_matches`, `topic_match`, `headers_match`; port `QueuePublisher` (`send`, `declare_queue|exchange|binding`),
  `MemoryQueuePublisher`, `set_publisher`; API `/api/queues/**`, `/api/exchanges/**`.
- **requires:** R03, `app.core` (slug, redaction, channels).

## (c) Jak działa
1. `config.py` waliduje jak RabbitMQ: typ `classic|quorum` (quorum: durable, bez exclusive/auto-delete/priorytetu), argumenty
   `x-message-ttl`, `x-max-length`, `x-overflow` (`drop-head|reject-publish|reject-publish-dlx`), `x-max-priority` (1..255),
   `x-delivery-limit` (tylko quorum), `x-dead-letter-exchange`, `x-dead-letter-routing-key`. Typ kolejki i exchange niezmienny (409).
2. `routing.py`: direct (równy klucz), topic (`*` = słowo, `#` = 0..n słów), fanout, headers (`x-match all|any`). Pusty exchange = kolejka o nazwie klucza.
3. `broker.py`: `enqueue` liczy TTL (min z kolejki i `expiration`), obcina priorytet, pilnuje `x-max-length`; `dead_letter` dopisuje `x-death`
   (najnowsza pierwsza) i `x-first-death-*`, kieruje na DLX. Kolejka z `exchange` (stare API) publikuje przez ten exchange.
4. `delivery.py`: `consume` (prefetch dla ręcznego ack, priorytet, licznik dostarczeń, `x-delivery-limit` → DLQ „delivery_limit”,
   symulacja odrzuceń `config.reject` → DLQ „rejected”), `ack`, `nack(requeue)`, `stats` (ready/unacked/held/dead + konsumenci),
   `replay` z DLQ do `x-first-death-queue`, `purge` (tylko gotowe).
5. `config.state`: `ok`, `paused` (komunikaty `held` do wznowienia), `unavailable` (503) — W5 dla kolejek.
6. `create_dlq`: exchange `{q}.dlx` + kolejka `{q}.dlq` + binding, argumenty DLX na `{q}`. Natywny AMQP 0-9-1 (klienci łączą się wprost) — moduł `amqp_wire` (R16) na tym samym stanie.
7. `configure_queue` działa także na kolejkach wygenerowanych dla obiektu (to konfiguracja brokera, nie definicja).

## (d) Granice
- Bez vhostów i uprawnień; nazwy exchange globalne. TTL sprawdzany leniwie (przy każdym dostępie do kolejki).

## (e) Testy
- [x] `tests/test_queues.py`, `tests/test_rabbit_sim.py` (routing, walidacja, priorytet/prefetch/ack, DLQ po nack/TTL/max-length/delivery-limit, replay, purge, stan)

## (f) Referencje
- wymagania W5, W7 (historia git, commit `2f163ab`: `todo/freerest.md`); D13 w [docs/ARCHITECTURE.md](../../../docs/ARCHITECTURE.md)
