# F10 — generators

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (W4)

## (a) Cel

Karta „Generator” na ekranach tematu i kolejki: scenariusz, źródło danych, liczba i tempo, postęp i stop.

## (b) Kontrakt

- **provides:** `GeneratorCard` (`targetKind`, `target`, `onSent`, `object`), `RecordPicker`, typ `GeneratorRun`.
- **requires:** F02. **api_requires:** R14 (`/api/generators/**`).

## (c) Jak działa

1. Wybór scenariusza i źródła chipami (bez `<select>`), liczby w polach, szablon JSON w `Area`.
2. Gdy jakiś przebieg działa, karta odpytuje `/api/generators?target=` co sekundę i woła `onSent` (odświeżenie logu kanału).
3. `object` (kanał obiektu, `managed_object` tematu/kolejki): źródło „rekordy” bierze obiekt kanału, szablon domyślny `{event: "{obiekt}.created", object, record: "{{record}}"}`, `expand` z `publish_expand`.
   „Wybierz rekordy” otwiera `RecordPicker` (`record-picker.tsx`): wyszukiwanie, zaznaczenie w kolejności, podgląd JSON rekordu → `record_ids`.
4. Wiersz przebiegu pokazuje status, `wysłane / razem` i przycisk „Zatrzymaj”.

## (e) Testy

- [x] `index.test.tsx`: burst z rekordów, postęp, zatrzymanie; wybór rekordów kanału obiektu w oknie → `record_ids`, `expand`, szablon zdarzenia.
