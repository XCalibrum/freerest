# F14 — mapper

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (D35)

## (a) Cel
Edytor mappingu łącznika: przeciąganie pól z drzewa schematu źródła na drzewo schematu celu, transformacje na regule.

## (b) Kontrakt
- **provides:** `MapperPage` (`/lacznik/:slug/polaczenie/:opId/mapowanie/zadanie|odpowiedz`, `.../mapowanie/blad/:ruleIdx`).
- **requires:** F01, F02 (`Lines`), F13 (typy `Connector`, `Route`), R19 (`/api/mapping/tree`, `/transforms`, `/preview`), R20 (`GET /api/connectors/{slug}/mapping/{op}/{strona}`, `PATCH /api/connectors/{slug}`).

## (c) Jak działa
1. Trzy kolumny: drzewo źródła i cel z planu połączenia (`GET .../mapping/{op}/{strona}`: żądanie `request.*` → `{body, path, query}`, odpowiedź `response.body.*` + `request.*`, błąd `error.*` + `request.*`), reguły, drzewo celu.
   Na wąskim ekranie jedna pod drugą. Drzewa z `POST /api/mapping/tree` (ta sama logika co silnik).
2. Regułę tworzy przeciągnięcie (natywne HTML5 DnD) albo klik pola źródła i klik pola celu (Enter działa jak klik).
   Tablica na tablicę tworzy `foreach` i otwiera mapowanie elementu (drzewa zawężone do `item.*` i pól elementu celu, „Poziom wyżej”).
3. Panel reguły: źródło (ścieżka, stała, szablon z wstawianiem `{{...}}` kliknięciem pola źródła), transformacje z katalogu
   (dodawanie, kolejność, parametry JSON), usunięcie.
4. Linie SVG nad kolumnami (`Lines` z design_system), przeliczane przy przewijaniu, kliknięciu i zmianie rozmiaru. Najechanie podświetla oba pola.
5. Pasek ostrzeżeń z pokrycia (`/preview` z `target_schema`), klik przewija do pola. Podgląd na żywo z wejściem wygenerowanym ze schematu.
6. „Mapuj automatycznie”: pola o tej samej nazwie (bez względu na wielkość liter, `_`, `-`), tylko niezmapowane cele.
7. Każda zmiana zapisuje reguły w połączeniu (PATCH `routes` łącznika: `request_mapping`, `response_mapping` albo `errors[i].mapping`).

## (d) Granice
- Bez zewnętrznych bibliotek DnD. Linie tylko na szerokim ekranie (kolumny obok siebie).

## (e) Testy
- [x] `src/modules/mapper/index.test.tsx`: reguła klik-klik, przez `dragStart/drop`, `foreach` dla tablic, transformacja, ostrzeżenie o wymaganym polu, auto-mapowanie.

## (f) Referencje
- ADR D35 w [docs/ARCHITECTURE.md](../../../../docs/ARCHITECTURE.md).
