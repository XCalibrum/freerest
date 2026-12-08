# F11 — channels

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (W5/W7)

## (a) Cel
Wspólne kontrolki ekranów tematu (Kafka) i kolejki (Rabbit).

## (b) Kontrakt
- **provides:** `ChannelHealthCard` (stan `ok|paused|unavailable` + reguła odrzucania `percent`/`when`), `StateBadge`, `BrokersCard` (Ustawienia: stan i restart brokerów),
  `JsonField` (JSON zapisywany po wyjściu z pola), `parseJson`, typy `ChannelHealth`, `RejectRule`.
- **requires:** F02.

## (c) Jak działa
1. Stan i reguła zapisują się od razu (`onChange` z fragmentem konfiguracji → `PUT /config` kanału).
2. Warunek odrzucania: pole (`payload.*`, `headers.*`, `key`, `routing_key`), operator chipem, wartość.

## (e) Testy
- [x] pośrednio: `events/broker.test.tsx`, `queues/broker.test.tsx`.
