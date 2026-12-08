# R05 — objects

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.13.0 · **Źródło:** nowy

## (a) Cel
Definicje obiektów (typy danych z polami) i magazyn rekordów, na których operują mocki. Obiekt jest systemowo-neutralny: należy do 0..N systemów (`systems`).

## (b) Kontrakt
- **provides:** `ObjectDef`, `ObjectRecord`, `create_object`, `update_object`, `get_object`, `get_object_by_key`,
  `list_objects`, `delete_object`, `assign_object`, `unassign_object`, `rename_object_system`, `create_record`, `query_records`, `get_record`, `update_record`, `delete_record`,
  API `/api/objects/**`.
- **requires:** R03 (Owned, current_user), core (errors, text, redaction po stronie routera); port `ObjectProvisioner` (realizacja w R06).

## (c) Jak działa
1. Klucze obiektów i pól slughowane, klucz obiektu unikalny globalnie.
2. Pola: `text|number|boolean|date|choice|reference`; reference wskazuje obiekt, wartość to id rekordu.
3. Usuwanie pola ukrywa je (`hidden`) i zastrzega klucz (`retired_keys`).
4. Rekordy: walidacja wymagań i typów, unikalność (409 `objects.value_taken`), miękkie usuwanie.
   Lista rekordów: parametry zapytania to filtry dosłowne, poza `limit`, `offset` i `q` (fragment tekstu w id albo jawnych polach — lookup referencji).
5. Router zwraca wartości pól `masked` zamaskowane (`app.core.redaction`).
7. Relacje (`relations.py`): z pól `reference` powstaje graf — do przodu (`one`, nazwa = klucz pola, rozwinięcie podmienia id na rekord albo `null`)
   i wsteczne (`many`, nazwa = `reverse_name` pola albo klucz obiektu źródłowego; `{obiekt}_by_{pole}` przy kilku polach do tego samego celu; rozwinięcie dokłada listę).
   `expand` = `a,b.c` (do 5 poziomów, lista wsteczna do 100; `strict=False` pomija gałąź z relacją, której już nie ma). Nazwa relacji nie może zasłaniać pola ani innej relacji (`objects.relation_name_taken`).
   `publish_expand` obiektu mówi, które relacje niosą komunikaty kanałów par. Zmiana referencji wywołuje `provisioner.sync` także dla obiektów docelowych.
6. `assign_object` dodaje slug systemu do `systems` i prosi provisioner o zasoby pary; `unassign_object` zdejmie przypisanie i odda zasoby pary do usunięcia. `delete_object` kasuje wszystko, co wygenerowane dla wszystkich par. `systems` w `create_object`/`update_object` robi to samo hurtem (W2).

## (d) Granice
- Nie wie o systemach, usługach ani runtime mocków.

## (e) Kryteria akceptacji i testy
- [x] CRUD definicji, walidacja pól, unikalność, maskowanie, filtry rekordów
- [x] `tests/test_relations.py`: graf do przodu/wstecz, `reverse_name`, kolizja nazw, expand (zagnieżdżony, lista, maskowanie, cykl, usunięty rekord)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/objects`

## (f) Referencje
- Plan realizacji: Faza 1
