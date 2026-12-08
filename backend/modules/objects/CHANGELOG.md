# CHANGELOG — objects

## 0.16.0
- `write_nested` (`nested.py`): zapis rekordu razem z relacjami — relacja do przodu jako obiekt (tworzy albo aktualizuje), wsteczna jako lista pozycji; przy aktualizacji lista to pełny stan (pominięte pozycje są usuwane, ponad 100 pozycji → 400). Całość atomowa, błąd wskazuje pozycję (`order-product[0]: …`).
- `aggregate_roots`: rekordy nadrzędne, których `publish_expand` niesie zmienione rekordy (łańcuchy list wstecznych).
- `create_record`/`update_record`/`delete_record` przyjmują `commit=False`.

## 0.15.0
- Obiekt z identyfikatorem (`id_field`) jedzie do odbiorcy bez wewnętrznego `id`: w odpowiedziach mocków, komunikatach tematów i kolejek, generatorze z rekordów i rozwiniętych relacjach. Pola referencji wskazujące taki obiekt niosą wartość jego identyfikatora zamiast wewnętrznego id (`present_records`). Przechowywanie bez zmian (referencje trzymają id rekordu); API administracyjne (`/api/objects/.../records`) nadal zwraca `id`.
- Wejście: pole referencji i filtr `?pole=` przyjmują identyfikator obiektu docelowego albo jego id (`resolve_ref`). W szablonach `{{record.id}}` zwraca identyfikator widoczny w odpowiedzi.

## 0.14.0
- `rename_field` / `POST /api/objects/{id}/fields/{klucz}/rename` `{"key": ...}`: zmiana klucza pola z migracją wartości w rekordach (także usuniętych), `id_field` i ścieżek `publish_expand` we wszystkich obiektach (relacja do przodu i domyślna `{obiekt}_by_{pole}` niosą klucz pola); potem przegenerowanie mocków obiektu i powiązanych. Klucz zajęty lub wycofany → 400 `objects.key_taken`, brak pola → 404.
## 0.13.0
- `expand` do 5 poziomów (`MAX_DEPTH`, wcześniej 3) — agregaty typu zamówienie → pozycje → produkt → … w komunikatach i REST.
- `expand_records(..., strict=False)`: gałąź z nieznaną relacją jest pomijana zamiast przerywać całe rozwinięcie (publikacja komunikatów po zmianie pól).

## 0.12.0
- Relacje wyliczane z pól `reference` (`relations.py`): do przodu (`one`, nazwa = klucz pola) i wsteczne (`many`, nazwa = `reverse_name` pola albo klucz obiektu źródłowego, `{obiekt}_by_{pole}` przy kilku polach do tego samego celu). Kolizja nazwy relacji z polem lub inną relacją → 400 `objects.relation_name_taken`.
- `expand_records`/`parse_expand`/`check_expand`/`expand_paths`: rozwijanie hurtem (bez N+1), zagnieżdżenia kropką do 3 poziomów (`objects.expand_too_deep`), lista wsteczna do 100 rekordów, nieznana relacja → 400 `objects.unknown_relation`.
- API: `GET /api/objects/{key}/relations`, `?expand=` w liście rekordów i `GET /api/objects/records/{id}` (rekordy dociągnięte maskowane wg własnego obiektu).
- `publish_expand` obiektu: relacje dokładane do rekordu w komunikatach tematów i kolejek par (walidowane).
- Zmiana pól referencji (i usunięcie obiektu) synchronizuje także mocki obiektów docelowych — ich relacje wsteczne się zmieniają.

## 0.11.0
- `GET /api/objects/{key}/records?q=`: fragment tekstu (bez wielkości liter) w id rekordu albo w jawnym polu (text/number/choice/date, bez maskowanych i ukrytych) — źródło lookupu referencji w UI; `q` nie jest już filtrem dosłownym pola o kluczu `q`.
- `GET /api/objects/records/{id}`: jeden rekord (wartości maskowane zamaskowane) — etykieta wybranej referencji.

## 0.10.0
- Pola `searchable` (checkbox per pole): wartości takich pól wchodzą w złożony identyfikator adresu mocków CRUD. `find_record` dopasowuje `/{obiekt}/{v1}/{v2}` — i‑ta wartość to i‑te pole-search (najpierw `id_field`, potem `searchable` w kolejności pól). Wewnętrzne id rekordu działa zawsze.

## 0.9.0
- Picklista (`choice`): klucze bez pustych i powtórzeń, `restricted` (domyślnie `true`). Otwarta picklista przyjmuje każdą wartość, zamknięta wymaga kluczy.
- `id_field` obiektu: pole, po którym mocki CRUD (`get`/`update`/`delete`/`set_field`) szukają rekordu w `/{obiekt}/{id}` (`find_record`). Wewnętrzne id rekordu działa zawsze, usunięcie pola czyści identyfikator.
- Reguły walidacji pola (`rules`): `min`/`max` (liczby), `min_length`/`max_length`/`pattern` (tekst) i jeden komunikat `message` z bindingami `{{label}}`, `{{field}}`, `{{value}}`. Rekord łamiący regułę nie zapisze się, mock odpowiada błędem walidacji.
- Poprawka: `PUT` obiektu z listą pól gubił pola już istniejące (zmieniał je, ale nie dodawał do wyniku). Teraz pola są zachowane, zmiana reguł działa per pole.

## 0.8.0
- `rename_object_system`: podmiana klucza systemu w `ObjectDef.systems`, gdy system zmieni nazwę API.

## 0.7.0
- list_objects / `GET /api/objects`: `q` filtrowane w SQL (klucz i nazwa, bez wielkości liter), nowe `exclude_system`, `offset`, `limit` — UI pyta o porcję zamiast o tysiące obiektów.

## 0.6.0
- Refaktor bez zmiany zachowania: `records.py` (rekordy, walidacja wartości) wydzielone z service.py (441 → 272 linie).
- Typ pola json (zagnieżdżony obiekt/tablica bez spłaszczania); jawny klucz-identyfikator pola (customerId, birth_date) nie jest slugifikowany — kontrakt importowanego API zostaje.

## 0.5.0
- assign_object(..., dead_letter=True) i port ObjectProvisioner.provision(..., dead_letter=) — W7 domyślne DLQ/DLT z możliwością wyłączenia.

## 0.4.0
- W2: `create_object(systems=[...])` i `update_object({"systems": [...]})` — sama deklaracja obiektu wystawia mocki CRUD i kanały w podanych systemach; zmiana listy przypina/odpina pary. Nieznany system cofa utworzenie (404, obiekt nie zostaje).

## 0.3.0
- M2M (D22): `ObjectDef.systems` to lista slugów systemów zamiast pojedynczego `system`; obiekt jest systemowo-neutralny.
- `assign_object` / `unassign_object` — przypięcie obiektu do systemu (z generacją zasobów pary przez port `ObjectProvisioner`) i odpięcie (kasuje tylko zasoby tej pary).
- `create_object` bez parametru `system` i bez automatycznej ekspozycji przy tworzeniu; `update_object` synchronizuje wygenerowane endpointy we wszystkich parach.
- `get_object_exposure(object, system_slug)` — opis mocków i kanałów wygenerowanych dla konkretnej pary.

## 0.2.0
- Odczyt definicji po kluczu (dawniej tylko po identyfikatorze, przez co ekran obiektu był pusty).
- Pole `folder` (grupa z `modules/folders`), plakieta rodzaju danych bez zmian.

## 0.1.0
- Definicje obiektów z polami (typy, wymagane, unikalne, maskowane, referencje) i magazyn rekordów.
