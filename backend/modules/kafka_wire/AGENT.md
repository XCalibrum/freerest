# R15 — kafka_wire

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.4.0 · **Źródło:** nowy (freerest jako prawdziwy broker Kafki)

## (a) Cel
Testowana aplikacja łączy się zwykłym klientem Kafki (`bootstrap.servers = host:9092`) bezpośrednio z freerest.
Protokół to tylko nowe wejście do symulacji `events`: te same tematy, partycje, offsety, stany awarii, log w UI.

## (b) Kontrakt
- **provides:** `KafkaWireServer`, `start_kafka(bind_host, port, advertised_host, retry_for=0)`, `stop_kafka()`, `wire_status()`.
- **requires:** R11 (`get_topic`, `list_topics`, `publish_event`, `EventLog`, `TopicDef`), R01 (`app.core.db.holder`, błędy).

## (c) Jak działa
1. `codec.py`: typy proste, varinty, struktury opisane polami z zakresem wersji; wersje flexible (compact + tagged fields).
2. `schemas.py`: schematy API i zakresy wersji (ogłaszane w ApiVersions). `records.py`: RecordBatch v2, CRC-32C, gzip.
3. `values.py`: bajty ↔ payload (JSON wprost; tekst → `{"$text"}`, binaria → `{"$base64"}`; JSON wraca zwięzły).
4. `handlers.py`: jeden broker (node 0) liderem wszystkich partycji, advertised = `FREEREST_PUBLIC_HOST`/nazwa komputera.
   Produce → `publish_event` (partycja od klienta, źródło `kafka:{client_id}@{ip}`); Fetch czyta `EventLog` od offsetu
   (long polling do `max_wait_ms`); stan `unavailable` → `LEADER_NOT_AVAILABLE`, `paused` → rekord `held` (offset -1).
5. `coordinator.py` + `groups.py`: grupy „classic” — stany Empty/PreparingRebalance/CompletingRebalance/Stable, członkowie
   w pamięci, przydział partycji liczy lider (klient), offsety w `ConsumerOffset` (UI: lag, reset → rebalans przez `on_group_reset`).
6. `server.py`: ramki, nagłówki żądań v1/v2, jedno żądanie naraz na połączeniu; `acks=0` bez odpowiedzi.

## (d) Granice
- Bez transakcji, statycznego członkostwa (`group.instance.id` jak zwykły członek), protokołu grup KIP-848, SASL/TLS,
  kompresji snappy/lz4/zstd (`UNSUPPORTED_COMPRESSION_TYPE`), Fetch v13+ (topic id). Znacznik czasu rekordu = czas przyjęcia.

## (e) Testy
- [x] `tests/test_codec.py` (CRC-32C, varinty, RecordBatch, flexible, wartości), `tests/test_states.py` (awarie, limity),
  `tests/test_aiokafka.py`, `tests/test_librdkafka.py` (prawdziwe klienty), start/port zajęty,
  `tests/test_groups.py` (commit i wznowienie, dwa konsumenty dzielą partycje, reset z UI, AdminClient).

## (f) Referencje
- docs/ARCHITECTURE.md D29; Kafka protocol guide, `clients/src/main/resources/common/message/*.json`.
