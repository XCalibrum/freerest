# R11 — events

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 1.5.0 · **Źródło:** nowy (W7: Kafka jak prawdziwy broker)

## (a) Cel
Tematy Kafki w mocku zachowują się jak na prawdziwym brokerze: partycje i offsety, klucz i nagłówki, retencja i kompakcja,
grupy konsumentów z lagiem, DLT/retry, replay i purge. Temat należy do systemu.

## (b) Kontrakt
- **provides:** `TopicDef` (`config`, `dead_letter_of`, `offsets_json`), `EventLog` (klucz, nagłówki, partycja, offset, status), `ConsumerOffset`;
  `create_topic`, `configure_topic`, `update_topic`, `get_topic`, `list_topics`, `delete_topic`, `unassign_topic_system`, `rename_topic_system`, `dlt_slug`, `retry_slug`;
  `publish_event(…, key=, headers=, partition=)`, `topic_events`, `apply_retention`, `release_held`, `purge`;
  `consume`, `groups`, `add_live_groups`, `reset_group`, `nack`, `forward_failed`, `replay`; `murmur2`, `partition_for`;
  port `EventPublisher` (`send`, `declare`), `MemoryEventPublisher`, `set_publisher`; API `/api/topics/**`.
- **requires:** R03, `app.core` (slug, channels).

## (c) Jak działa
1. `config.py`: `partitions` (tylko w górę), `replication_factor` (≤ 3, symulowany), `retention_ms`, `retention_bytes`, `cleanup_policy`
   (`delete|compact|compact,delete`), `max_message_bytes`, `schema` (JSON Schema), `dead_letter`, `retries` (≤ 5), `retry_delay_ms`,
   `state` (`ok|paused|unavailable` — W5), `reject` (`percent`, `when`) — symulacja błędów konsumpcji.
2. `log.py`: partycja = murmur2(klucz) jak domyślny partycjoner Kafki (bez klucza round-robin), offset z `offsets_json` (nie cofa się po purge);
   błędy: 413 za duży rekord, 400 schemat, `events.key_required` na temacie compact, 503 gdy niedostępny; `paused` → rekord `held` do wznowienia.
   Retencja natychmiastowa (wiek, rozmiar partycji, kompakcja do ostatniego rekordu klucza).
3. `consume.py`: `GET /consume?group=&client=` jak `poll()` z auto-commit; `groups` = offset zatwierdzony, log-end i lag per partycja plus aktywne grupy z `add_live_groups` (też bez commitu);
   `reset_group` (`earliest|latest|offset`). Odrzucony rekord (symulacja albo `nack`) idzie do `{t}.retry-{n}` (widoczny po `retry_delay_ms`)
   i w końcu do `{t}.DLT` z nagłówkami `kafka_dlt-original-topic|partition|offset`, `kafka_dlt-exception-message`. `replay` z DLT na temat źródłowy.
4. Tematy DLT/retry tworzy i usuwa konfiguracja tematu źródłowego (`dead_letter_of`, tylko do podglądu). `configure_topic` działa też na tematach wygenerowanych.
5. Natywny protokół Kafki (klienci łączą się wprost) — moduł `kafka_wire` (R15) na tym samym stanie; `on_group_reset` powiadamia go o resecie offsetów.

## (d) Granice
- Kompakcja i retencja są natychmiastowe (bez segmentów i „dirty ratio”). Brak transakcji i idempotentnego producenta.

## (e) Testy
- [x] `tests/test_events.py`, `tests/test_kafka_sim.py` (walidacja konfiguracji, klucz→partycja, limity/schemat/compact, grupy i reset, retry→DLT→replay, nack, wstrzymanie)

## (f) Referencje
- wymagania W5, W7 (historia git, commit `2f163ab`: `todo/freerest.md`); D7, D17 w [docs/ARCHITECTURE.md](../../../docs/ARCHITECTURE.md)
