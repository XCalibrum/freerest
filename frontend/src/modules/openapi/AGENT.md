# F08 — openapi

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.6.0 · **Źródło:** nowy

## (a) Cel
Ekran wklejenia definicji usług (OpenAPI JSON/YAML albo WSDL XML), podgląd paczki przed zapisem i zapis jako mock.

## (b) Kontrakt
- **provides:** `OpenApiImportPage`.
- **requires:** F01, F02, R08 (`/api/openapi/**`).

## (c) Jak działa
1. Klucz i nazwa systemu plus pole z definicją (JSON, YAML albo XML — backend sam rozpoznaje).
2. „Podgląd” pokazuje paczkę, jaką dałaby definicja, bez zapisu.
3. „Zapisz jako mock” stosuje paczkę i przechodzi do systemu.
4. Formularz i podgląd to dwie kolumny z przeciąganą granicą (na wąskim ekranie jedna pod drugą).

## (d) Granice
- Tylko definicja wklejona z pola, bez pobierania pliku z dysku.

## (e) Testy
- [x] `src/modules/openapi/index.test.tsx`: podgląd paczki z definicji.

## (f) Referencje
- Plan realizacji: Faza 3 (R08), Faza 5b
