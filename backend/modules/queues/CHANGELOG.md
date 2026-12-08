# CHANGELOG — queues

## 1.6.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 1.6.0
- Wiadomości kolejki stronicowane: `GET /api/queues/{slug}/messages?limit=&offset=` i licznik `GET …/messages/count` → `{total}`.

## 1.5.0
- Widok komunikatu dla słuchaczy publikacji ma też `exchange` (strumień na żywo R21).
- Martwy komunikat (TTL, max-length, nack/reject) zapisuje zdarzenie w logu brokera (`freerest.queues`).

## 1.4.0
- Słuchacze publikacji: `add_publish_listener(callback)` wołany po umieszczeniu komunikatu w kolejce (`enqueue`: publikacja
  HTTP, amqp_wire, exchange, DLX, replay), w tle (`app.core.listeners.PublishHub`). Używają łączniki (R20).

## 1.3.0
- `rename_queue_system`: gdy system zmienia nazwę API, kolejki i exchange które go wskazywały przechodzą na nowy klucz.

## 1.2.0
- Usunięty `RabbitQueuePublisher` (tryb zewnętrznego RabbitMQ) — freerest sam jest brokerem (`amqp_wire`, D29).

## 1.1.0
- Nazwa kolejki: poprawna nazwa (billing.invoices) zostaje, zapis ludzki → slug (channel_name).

## 1.0.0
- W7: Rabbit jak prawdziwy broker — exchange direct/topic/fanout/headers, bindingi, typ classic/quorum, argumenty x-*, właściwości AMQP, konsumpcja z prefetch/ack/nack, DLX z x-death (nack, TTL, max-length, delivery-limit), utwórz DLQ, replay, purge, stan ok/paused/unavailable, deklaracja na Rabbicie.

## 0.5.0
- Zmiana kontraktu: foldery tylko dla systemów i obiektów. `QueueDef` bez pola `folder` (kolumnę usuwa migracja, pole w starych paczkach ignorowane).

## 0.4.0
- Publikacja przez API zapisuje jako źródło `source` z ciała żądania, a gdy brak — adres klienta (W1: widomo, kto wysłał).
## 0.3.0
- Kolejka należy do systemu: pole `system` (slug dawcy kanału), `list_queues(session, system)` i filtr `?system=` w API, `unassign_queue_system` przy usunięciu systemu.
- `get_queue` przyjmuje identyfikator albo klucz (UI i paczki linkują slugiem).

## 0.2.0
- Plakieta kanału w odpowiedzi (`channel: "rabbit"`) i pole `folder` kolejki.

## 0.1.0
- Kolejki RabbitMQ: definicje, dostarczenie wiadomości, log i port `QueuePublisher` (atrapa pamięciowa oraz aio-pika).
