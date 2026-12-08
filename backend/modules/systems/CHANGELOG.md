# CHANGELOG — systems

## 0.16.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.16.0
- Pole systemu `mcp_excluded`: usługi i kanały wyłączone z serwera MCP.

## 0.15.0
- Pole systemu `mcp_enabled` (domyślnie wyłączone): system wystawiony jako serwer MCP (D41).
- Publiczne `body_fields` (pola treści żądania endpointu) dla modułu `mcp_server`.

## 0.14.0
- `POST /api/brokers/restart`: restart wbudowanych brokerów (`app.brokers.restart_brokers`), odpowiedź jak `GET /api/brokers`.
- Wygenerowane CRUD-y pary dostają relacje obiektu: REST `GET /{obiekt}/{id}/{relacja}` i parametr `expand` w `GET /{obiekt}` i `GET /{obiekt}/{id}`; SOAP `get_{obiekt}_{relacja}` / `list_{obiekt}_{relacja}` i element `expand` w `get_`/`list_`. Kontrakt OpenAPI opisuje `expand` listą relacji.
- `publish.expand` z `publish_expand` obiektu (ścieżki relacji, których już nie ma, pomijane).
- `sync` liczy różnicę: dodaje i usuwa endpointy relacji, resztę aktualizuje, zachowując ustawioną awarię endpointu (`spec.fault`).

## 0.13.0
- Publiczne `public_base` i `brokers` (adres API i brokerów do podania klientom), używane przez kontrakt łączników (R20).

## 0.12.0
- Zmiana nazwy API systemu zapisuje się w bazie (wcześniej `flush` bez `commit`, po odświeżeniu wracała stara nazwa).
- Tryb awarii `bad_request` (domyślnie 400, `service.bad_request`). Własne ciało awarii: `fault_body` usługi i `fault.body` endpointu.
- `error_template` usługi: szablon każdej odpowiedzi błędu REST (bindingi `{{error.status|code|message|issues}}`), ustawiany przez `PUT /api/services/{id}/fault` także na usługach tylko do podglądu.
- `GET /api/systems` zwraca `summary` (endpointy REST, operacje SOAP, tematy, kolejki bez DLT/DLQ) do kafelków wykazu.

## 0.11.0
- Eksport kontraktu (`contract.py`): `GET /api/systems/{ref}/openapi.json` (OpenAPI 3.0 usług REST, pola treści z `spec.params` i odwołań `{{request.body.*}}`, przykład odpowiedzi z szablonu sukcesu, opis z `spec.summary`) i `GET /api/systems/{ref}/services/{slug}/wsdl` (WSDL 1.1 document/literal usługi SOAP). Adres serwera to publiczny adres freerest. Kontrakt (`/access`) podaje `publish_webhook` (format wysyłki zwrotnej).

## 0.10.0
- `update_system` przyjmuje `slug`: zmiana nazwy API systemu przenosi adres (mocki i `/api/systems/{slug}`), a stary klucz podmieniają `rename_topic_system`, `rename_queue_system` i `rename_object_system`; kolizja daje 409 `systems.slug_taken`, pusty klucz 400.
- Po zmianie nazwy API odświeżone są specyfikacje CRUD wygenerowanych endpointów (`sync` provisionera), więc `publish.topic`/`publish.queue` wskazują nowe kanały pary.
- Provisioner wiąże parę (obiekt, system) po realnych encjach (`managed_object` + `system`), więc kanały pary po zmianie nazwy API nadal publikują, a `detach_object` sprząta ich zasoby.

## 0.9.0
- Refaktor bez zmiany zachowania: `endpoints.py` (endpointy, tryby awarii) i `access.py` (kontrakt systemu) wydzielone z service.py (438 → 221 linii).
- GET /api/systems/{s}/access: api_base, brokers (adresy Kafki/Rabbita, hasło zamaskowane), exchanges, id/opis/fault_mode usługi, fault_mode i managed_object endpointu — dane dla widoku kontraktu systemu.

## 0.8.0
- W7: zasoby pary (obiekt, system) domyślnie z DLT (dead_letter tematu) i DLQ (create_dlq); attach_object(dead_letter=False) wyłącza; odpięcie usuwa też DLQ/DLX/exchange pary. Specyfikacje CRUD wydzielone do crud_specs.py.

## 0.7.0
- W5: tryb awarii usługi `fault_mode` (ok/unavailable/timeout/reset/slow/error) i `fault_delay`, domyślne status/kod/treść per tryb (503/504/500), `PUT /api/services/{id}/fault` i `PUT /api/endpoints/{id}/fault` działają także na zasobach tylko do podglądu; `spec.fault` endpointu walidowany.

## 0.6.0
- M2M (D22): `attach_object` (`POST /api/systems/{slug}/objects`) i `detach_object` (`DELETE /api/systems/{slug}/objects/{key}`) — przypięcie istniejącej definicji obiektu do systemu generuje zasoby pary: mocki `REST {key}-rest` i `SOAP {key}-soap` oraz kanały `{key}-{system}-topic` / `{key}-{system}-queue` (exchange `{key}-{system}-exchange`).
- Realizacja portu `ObjectProvisioner` (R05): `provision` idempotentne per para, `unprovision` kasuje tylko zasoby jednej pary, `deprovision` sprząta wszystkie pary, `sync` odświeża wygenerowane endpointy we wszystkich parach po edycji pól.
- `system_access.objects` pokazuje obiekty przypięte do systemu.

## 0.5.0
- Ścieżka endpointu REST zawsze zaczyna się od „/” (użytkownik może wpisać bez), pusta ścieżka jest odrzucana (`app.validation`).
- Ten sam adres w jednej usłudze to kolizja: `409 systems.path_taken` (dla SOAP liczy się sama nazwa operacji, bo metoda jest zawsze POST).
- `system_access`: adres usługi SOAP to `/soap/{system}/{service}` bez nazwy operacji — nazwa jedzie w kopercie, nie w URL-u.

## 0.4.0
- `GET /api/endpoints/{id}` — odczyt pojedynczego endpointu, bo edytor w UI linkuje endpoint po identyfikatorze.

## 0.3.0
- `system_access` zwraca kanały przypisane do systemu (`topics`/`queues` z `system == slug`) oraz `publish_topic`/`publish_queue` każdego endpointu.
- `delete_system` zdejmie system z jego tematów i kolejek (`unassign_topic_system`, `unassign_queue_system`).
- Moduł czyta i odpina kanały przez publiczne API R11/R12.

## 0.2.0
- Odczyt systemu po kluczu (dawniej tylko po identyfikatorze, przez co ekran systemu był pusty).
- `system_access`: adres wywołania usługi, endpointy z metodą i kluczem auth, topic Kafka i kolejka Rabbit publikowane przez system.
- Pole `folder` na systemie (grupa z `modules/folders`).

## 0.1.0
- Systemy, usługi (rest/soap, delay, awarie) i endpointy z konfiguracją w spec_json.
