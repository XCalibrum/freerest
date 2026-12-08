# CHANGELOG — kafka_wire

## 0.4.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.4.0
- `start_kafka(..., retry_for)` ponawia bind co 0,5 s (po `--reload` stary worker chwilę trzyma :9092); `stop()` czeka na zamknięcie serwera najwyżej 2 s.
- `Coordinator.topic_view(topic)` (członkowie i przydział partycji z bajtów subskrypcji/przydziału) rejestrowany w `events`
  przez `add_live_groups` — UI tematu widzi grupę od JoinGroup, nie dopiero od pierwszego OffsetCommit.

## 0.3.0
- Log brokera (`trace.py`, `app.core.brokerlog`): połączenie (po pierwszym żądaniu, z client.id), rozłączenie, każde
  żądanie API z grupą/tematami i kodami błędów. JoinGroup/SyncGroup/LeaveGroup/CreateTopics/DeleteTopics/InitProducerId
  jako INFO, rutyna (Fetch, Heartbeat, Metadata, …) jako DEBUG, błędy jako WARNING. Pole `Conn.announced`.

## 0.2.0
- Faza 2: grupy konsumentów „classic” (koordynator w pamięci: rebalans, przydział przez lidera, heartbeat, wygasanie sesji),
  OffsetCommit/Fetch na `consumer_offsets` (lag w UI), reset z UI wymusza rebalans, Describe/ListGroups, CreateTopics.

## 0.1.0
- Faza 1: freerest słucha protokołu Kafki (domyślnie :9092) na stanie `events` — produkcja (acks 0/1/-1,
  idempotentny producent, gzip) i odczyt (long polling, offsety, ListOffsets earliest/latest/czas). Wersje flexible.
  Testy na aiokafka i librdkafka (confluent-kafka).
