# R06 — systems

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.16.0 · **Źródło:** nowy

## (a) Cel
Systemy (kategorie), usługi (mocki rest/soap) i definicje endpointów z pełną konfiguracją; system jest też właścicielem kanałów (tematów i kolejek), które udostępnia, oraz par obiekt↔system (D22).

## (b) Kontrakt
- **provides:** `SystemDef`, `ServiceDef`, `EndpointDef`, CRUD-y (`create_system`, `get_system`, `get_system_by_slug`, `get_service_by_slug`, `list_endpoints` itd.), `attach_object`/`detach_object`, `ObjectProvisioner` (realizacja portu R05), `system_access`, eksport kontraktu (`contract.openapi_document`, `contract.wsdl_document`: `GET /api/systems/{ref}/openapi.json`, `GET /api/systems/{ref}/services/{slug}/wsdl`), API `/api/brokers` (+ `POST /api/brokers/restart`), `/api/systems/**`, `/api/services/**`, `/api/endpoints/**`.
- **requires:** R03; R05 (port `ObjectProvisioner`, który tu wstrzykujemy); R11 (`list_topics`/`unassign_topic_system`), R12 (`list_queues`/`unassign_queue_system`) — przez ich publiczne API.

## (c) Jak działa
1. Slug systemu unikalny globalnie, slug usługi w obrębie systemu. Czytanie i zmiana po kluczu (slug) albo po identyfikatorze. Zmiana `slug` systemu (jego nazwa API) przenosi adres: klucz podmienia się w tematach, kolejkach, exchange'ach i przypisaniach obiektów; slugi kanałów pary zostają bez zmian.
2. Przełączniki usługi: awaria degradacyjna (pierwszeństwo), zepsuta auth, delay stały/zakres.
3. Endpoint: metoda + ścieżka z parametrami `{x}` albo nazwa operacji SOAP, reszta w `spec_json`. Pojedynczy endpoint czytany po identyfikatorze (`GET /api/endpoints/{id}`), bo edytor w UI linkuje go właśnie tak. Ścieżka REST jest zawsze zapisywana z „/” z lewej, pusta jest odrzucana, a powtórka (metoda, ścieżka) w jednej usłudze daje `409 systems.path_taken` — inaczej dyspozytor nie wiedziałby, który zwrócić.
4. `system_access` (API `/api/systems/{ref}/access`) zbiera to, co trzeba wiedzieć, żeby się do systemu dostać: adres bazowy usługi (`/mock/{system}/{service}` albo `/soap/...`), pełne ścieżki endpointów, nazwa nagłówka auth i oczekiwana wartość, topic Kafka i kolejka Rabbit publikowane przez endpoint oraz całe kanały, których dawcą jest ten system (`topics`/`queues` z `system == slug`).
5. System ma pole `folder` (slug foldera rodzaju `system`), puste oznacza brak grupy.
6. `delete_system` zdejmie system z jego tematów i kolejek (`unassign_topic_system`, `unassign_queue_system`) i odpięcie obiektów tej pary, więc kanały zostają, ale bez dawcy.
7. `attach_object` (D22): dodaje slug systemu do `ObjectDef.systems` i przez `ObjectCrudProvisioner` generuje parę — mocki `REST {key}-rest` / `SOAP {key}-soap` z CRUD-em na magazynie rekordów oraz kanały `{key}-{system}-topic` / `{key}-{system}-queue`. `detach_object` kasuje wyłącznie zasoby tej pary. `sync` doprowadza wygenerowane endpointy we wszystkich parach do aktualnych pól i relacji obiektu (dodaje/usuwa endpointy relacji, zachowuje `spec.fault`).
8. Relacje w parze: REST `GET /{obiekt}/{id}/{relacja}` + `?expand=` w `GET` listy i rekordu; SOAP `get_{obiekt}_{relacja}` (do przodu) / `list_{obiekt}_{relacja}` (wstecz) + `<expand>` w `get_`/`list_`; `publish.expand` z `publish_expand` obiektu.

## (d) Granice
- Nie wykonuje reguł (to `runtime`). Tematów i kolejek nie obsługuje sam — czyta je i odpina przez publiczne API R11/R12. Definicji obiektów nie tworzy — tylko przypina istniejące (R05).

## (e) Kryteria akceptacji i testy
- [x] CRUD-y przez API, walidacja unikalności slugów
- [x] ścieżka z „/”, pusta odrzucona, kolizja (metoda, ścieżka) w jednej usłudze → 409
- [x] `system_access` z kanałami systemu i przypisaniem publish w endpointie
- [x] usunięcie systemu zdejmuje go z jego tematów i kolejek
- [x] `tests/test_relacje_mocki.py`: endpointy relacji (też wstecz), REST expand i sub-zasoby, SOAP, sync po zdjęciu referencji, awaria przetrwa sync, kontrakt, komunikaty i generator z relacjami
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/systems`

## (f) Referencje
- Plan realizacji: Faza 2, D17
