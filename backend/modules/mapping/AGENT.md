# R19 — mapping

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.4.0 · **Źródło:** nowy (D35)

## (a) Cel
Czysty silnik mappingu łączników: drzewa schematów, reguły, transformacje, wykonanie i walidacja pokrycia. Bez bazy.

## (b) Kontrakt
- **provides:** `apply_mapping(rules, ctx)`, `MappingError`, `get_path`/`set_path`/`parse`/`MISSING`, `schema_tree`/`tree_dicts`/`walk`/`Node`,
  `infer_schema`, `TRANSFORMS`/`catalog`/`apply_transforms`/`TransformError`, `render` (szablony `{{...}}`), `coverage`/`validate_rules`/`mapped_targets`.
- **API:** `GET /api/mapping/transforms`, `POST /api/mapping/tree`, `POST /api/mapping/operations`, `POST /api/mapping/schema/from-definition`,
  `GET /api/mapping/schema/from-endpoint/{id}`, `GET /api/mapping/schema/from-object/{key}`, `POST /api/mapping/schema/from-sample`, `POST /api/mapping/preview`.
- **requires:** R01 (`ValidationFailed`), R05 (`ObjectDef`), R06 (`EndpointDef`), R08 (`operation_schemas`).

## (c) Jak działa
- Ścieżki kropkowe z `[]` dla tablic: `items[].price`. `get_path` z `[]` zwraca listę, `set_path` z listą rozkłada ją po elementach.
- Reguła: `{target, source | const | template, transform[]}`, `source` może być listą ścieżek (np. do `concat`).
  Pętla: `{"foreach": {source, target, rules}}`, w środku `item.*` i `index`, cele względne wobec elementu. Pętle się zagnieżdżają.
- Brak wartości źródła i brak `default` = pole pominięte. Źródło i cel z `[]` = transformacje po elementach.
- Konteksty: `request.*`, `response.*`, `error.*`, `vars.*` (dowolny słownik). Szablony: składnia D12 plus `now`, `today`, `uuid`, `random`.
- `schema_tree`: `$ref` (`#/definitions`, `#/$defs`, `#/components/schemas`), `allOf` scala, `oneOf`/`anyOf` = pierwsza gałąź z flagą `variant`,
  tablice jako `x` + dzieci `x[].pole`, `masked` dla `format: password`/`x-masked`.
- `coverage`: `mapping.required_unmapped`, `mapping.unknown_target`, `mapping.unknown_transform`, `mapping.transform_args`, `mapping.transform_type`.

## (d) Granice — czego moduł NIE robi
- Silnik (`engine`, `schema`, `transforms`, `validate`) nie dotyka bazy. Bazę czyta tylko `sources` (endpoint, obiekt).
- XSLT tylko w `xslt.py` (D40). Bez JSONata i skryptów użytkownika.

## (e) Kryteria akceptacji i testy
- [x] mapowanie płaskie, zagnieżdżone, `foreach`, tablica w tablicy
- [x] każda transformacja ma test, `lookup` z wartością domyślną, `date_format` ISO → `dd.MM.yyyy`
- [x] `schema_tree` z `$ref` i `items`, `infer_schema` z próbki, `coverage` zgłasza brak wymaganego pola
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/mapping`

## (f) Referencje
- ADR D35 w [docs/ARCHITECTURE.md](../../../docs/ARCHITECTURE.md).
