# R14 — generators

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.3.0 · **Źródło:** nowy (W4)

## (a) Cel
Generator eventów (temat Kafki) i komunikatów (kolejka Rabbit) według scenariuszy testowych:
pojedynczy, seria, ciągły strumień, burst. Postęp widoczny, przebieg da się zatrzymać.

## (b) Kontrakt
- **provides:** `GeneratorRun`, `start_run`, `stop_run`, `get_run`, `list_runs`, `wait_run`, API `/api/generators/**`
  (`POST ""` z `?wait=true`, `GET ""?target=`, `GET /{id}`, `POST /{id}/stop`).
- **requires:** R05 (`get_object`, `query_records`), R07 (`render_template`, `Ctx`), R11 (`publish_event`, `get_topic`),
  R12 (`publish_message`, `get_queue_by_slug`).

## (c) Jak działa
1. `start_run` waliduje definicję, zapisuje `GeneratorRun` (status `running`) i odpala zadanie asyncio z własną sesją.
2. Scenariusz → harmonogram paczek: `single` = 1, `series` = `count` × 1 co `interval_ms`,
   `stream` = bez końca przy `count=0` (albo do `count`), `burst` = paczki po `burst_size` bez przerwy, między paczkami `interval_ms`.
3. Źródło: `template` (szablon JSON) albo `records` (rekordy obiektu po kolei, w kółko; szablon domyślnie `{{record}}`).
   Szablon wiąże `{{seq}}`, `{{now}}`, `{{uuid}}`, `{{random}}`, `{{record.*}}` (W6).
4. Opcje kanału (`key`, `headers`, `routing_key`, `properties`) przechodzą do publikacji (W7).
6. `record_ids` (w `options_json`) zawęża źródło `records` do wybranych rekordów w podanej kolejności; pola `json` zapisane tekstem są rozpakowywane.
7. `expand` przy źródle `records` (zapisane w `options_json`) rozwija relacje rekordów przed szablonem.
5. Stop jest kooperacyjny (`asyncio.Event`): bieżąca paczka kończy się, `sent` zgadza się z logiem kanału.

## (d) Granice
- Przebiegi żyją w procesie API: restart serwera kończy działające strumienie (status zostaje `running` w historii).
- `count` do 100 000, `interval_ms` do godziny.

## (e) Testy
- [x] `modules/generators/tests/test_generators.py`: single z bindowaniem, seria z rekordów na kolejkę, burst, stop strumienia z postępem, walidacja.

## (f) Referencje
- wymagania W4, W6 (historia git, commit `2f163ab`: `todo/freerest.md`)
