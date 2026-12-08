# R08 — openapi

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.3.0 · **Źródło:** nowy

## (a) Cel
Import definicji na działające mocki bez przepisywania pól, z zachowaniem kontraktu z definicji:
OpenAPI 3.0/3.1 i Swagger 2.0 (JSON albo YAML), WSDL 1.1/XSD (SOAP 1.1 i 1.2), AsyncAPI 2.x/3.0 (kanały Kafka i RabbitMQ).

## (b) Kontrakt
- **provides:** `detect_format`, `parse_definition`, `preview`, `import_definition`, `convert` (OpenAPI/Swagger), `convert_wsdl`, `convert_asyncapi`;
  API `/api/openapi/preview`, `/api/openapi/import`.
- **requires:** R03 (`current_user`), R10 (`apply_package`), `app.core` (slug, `channel_name`, błędy).

## (c) Jak działa
1. `detect_format`: XML → WSDL, klucz `asyncapi` → AsyncAPI, inaczej OpenAPI/Swagger. Nazwa systemu z `info.title`/`wsdl:service`, opis z wersją i oryginalnym adresem.
2. `schema.py`: lokalne `$ref` (`#/...`, także parametry, `requestBodies`, `responses`), `allOf`, `type` jako lista (3.1), pola z nazwą z kontraktu
   (`customerId` zostaje), enum → `choice`, obiekt/tablica → `json`, przykłady (example → default → enum → typ), `inline` dla JSON Schema tematu.
3. OpenAPI: zasób = kolekcja + `/{id}` (nazwa ze schematu `$ref`, inline → z ostatniego segmentu ścieżki). POST kolekcji → `create`
   (wymagane pola pilnowane), GET kolekcji → `list` zwracający **tablicę** (albo obiekt z polem tablicy), GET/PUT/PATCH/DELETE `/{id}` → `get`/`update`/`delete`,
   status z pierwszej odpowiedzi 2xx, 204 bez ciała. Pozostałe operacje (akcje, health) → przykład z definicji albo próbka ze schematu.
   Swagger 2.0: `definitions`, parametr `in: body`, `basePath`. Parametry na poziomie ścieżki łączone z parametrami operacji.
4. WSDL: wiele `xsd:schema`, `element ref`, `complexContent/extension`, zagnieżdżenia, `maxOccurs` (lista); styl document/literal i rpc.
   Odpowiedź = element wyjściowy: pola obecne w żądaniu wracają z żądania, reszta to próbka wg typu XSD. `soapAction` z bindingów zapisany w `spec.soap_action`.
   Obiekty = typy złożone i elementy niebędące kopertami operacji.
5. AsyncAPI: kanał Kafka → temat (`partitions`, `replicas`→RF, `topicConfiguration`: cleanup.policy, retention.ms/bytes, max.message.bytes; schemat payloadu → walidacja),
   kanał AMQP → kolejka (flagi) + exchange (typ) + binding z kluczem = adres kanału. Nazwy kanałów zostają (`user.signedup`).
6. `import_definition` stosuje paczkę jak każdą inną; eksport i ponowny import dają ten sam model.

## (d) Granice
- Bez `$ref` do plików zewnętrznych (komunikat: wklej wersję „bundle”), bez `oneOf`/`anyOf` w polach, bez WSDL 2.0.
- Uwierzytelnienie z `securitySchemes` nie jest odtwarzane (nie znamy oczekiwanej wartości klucza) — ustawia się je w edytorze endpointu.

## (e) Kryteria akceptacji i testy
- [x] `tests/test_openapi.py`: podgląd, import i CRUD, WSDL, round-trip
- [x] `tests/test_import_formats.py` + `tests/samples/`: Petstore OpenAPI 3.0 YAML, Swagger 2.0 JSON, OpenAPI 3.1 JSON, WSDL 1.1 (SOAP 1.1 i 1.2), AsyncAPI 2.6 Kafka, AsyncAPI 3.0 AMQP — każdy importowany i wołany jak przez klienta
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/openapi`

## (f) Referencje
- Plan realizacji: Faza 3, p. 7; wymagania: W3
