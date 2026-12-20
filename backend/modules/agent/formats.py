"""Opisy formatów danych dla agenta (`describe_format`): to, czego nie widać w schemacie narzędzia."""

_ENDPOINT = """\
spec endpointu (wszystkie pola opcjonalne):
{
  "auth": {"header": "x-api-key", "expected": "sekret", "fail_status": 401, "fail_code": "auth.denied", "fail_message": "Brak dostępu."},
  "params": [{"in": "query|path|header|body", "name": "pesel", "required": true}],
  "delay": "100-300",
  "every_nth": {"n": 5, "status": 429, "code": "service.rate_limited", "message": "Limit żądań."},
  "negatives": [{"when": WARUNEK, "status": 422, "code": "klient.zablokowany", "message": "Klient zablokowany.", "body": {...własne ciało, opcjonalnie}}],
  "behavior": ZACHOWANIE,
  "success": {"status": 200, "body": {...szablon odpowiedzi...}},
  "publish": {"topic": "klucz-tematu", "queue": "klucz-kolejki", "key": "{{record.id}}", "headers": {}, "payload": {...szablon...},
              "webhook": {"url": "https://...", "format": "json|soap", "headers": {}, "operation": "Notify", "namespace": "urn:x"}}
}
Kolejność: awaria, auth, params (400), negatives (pierwszy pasujący), behavior, success, publish.

Szablony (w success.body, payload, map, negatives.body i message):
{{request.body.pole}}, {{request.path.id}}, {{request.query.x}}, {{request.header.x-nazwa}}, {{record.pole}}, {{record.id}},
{{now}}, {{uuid}}, {{seq}}, {{random}}. Sam placeholder zachowuje typ: "{{record}}" daje cały rekord albo listę.

ZACHOWANIE (na rekordach obiektu, object = klucz obiektu):
- {"kind": "create", "object": "klient", "map": {"imie": "{{request.body.firstName}}", "status": "aktywny"}, "conflict_status": 409, "conflict_code": "klient.duplikat"}
- {"kind": "get", "object": "klient", "id": "{{request.path.id}}"}    brak rekordu = 404
- {"kind": "list", "object": "klient"}    filtry z query, w body: {"items": "{{record}}"}
- {"kind": "update", "object": "klient", "id": "{{request.path.id}}"}    pola z ciała żądania
- {"kind": "delete", "object": "klient", "id": "{{request.path.id}}"}
- {"kind": "set_field", "object": "klient", "id": "...", "field": "status", "value": "zablokowany", "if_already": {"status": 409, "code": "x", "message": "y"}}
- {"kind": "related", "object": "zamowienie", "id": "...", "relation": "klient"}
get i list przyjmują "expand": ["relacja"] oraz "expand_from_request": true (parametr ?expand=).
Bez behavior mock zwraca po prostu success.body.

WARUNEK: {"all": [...]}, {"any": [...]}, {"not": WARUNEK} albo liść
{"src": "body|query|path|header", "field": "kwota", "op": "eq|ne|in|not_in|prefix|suffix|missing|present|gt|gte|lt|lte", "value": 100}
Z magazynu rekordów: {"src": "store", "object": "klient", "lookup_from": {"src": "body", "field": "customerId"}, "field": "status", "op": "eq", "value": "zablokowany"}

SOAP: method POST, path = nazwa operacji, pola koperty są w request.body, odpowiedź sama dostaje kopertę.
Adresy: REST /mock/{system}/{usługa}{ścieżka}, SOAP POST /soap/{system}/{usługa}.
Zwykły CRUD na danych nie wymaga endpointów: wystarczy przypiąć obiekt do systemu (attach_object)."""

_OBJECT = """\
fields obiektu to lista:
{"key": "pesel", "label": "PESEL", "type": "text", "required": true, "unique": true, "masked": true, "searchable": true,
 "rules": {"min": 0, "max": 100, "min_length": 11, "max_length": 11, "pattern": "^\\\\d{11}$", "message": "Pole {{label}} ma złą wartość."}}
type: text, number, boolean, date (RRRR-MM-DD), choice, reference, json.
- choice: "options": ["aktywny", "zablokowany"], "restricted": true (tylko wartości z listy).
- reference: "reference": "klucz-obiektu", "reverse_name": "zamowienia". Wartość w rekordzie to id rekordu. Wskazywany obiekt musi istnieć.
masked: wartość zakryta w logach i na listach. Wszystko poza key albo label jest opcjonalne, typ domyślny to text.
id_field (w update_object): pole używane w adresie zamiast wewnętrznego id, najlepiej unique i required.
Przypięcie do systemu (systems albo attach_object) generuje: REST /mock/{system}/{obiekt}-rest, SOAP /soap/{system}/{obiekt}-soap,
temat {obiekt}-{system}-topic i kolejkę {obiekt}-{system}-queue ze zdarzeniami created, updated, deleted."""

_CHANNELS = """\
config tematu (Kafka), każde pole opcjonalne:
{"partitions": 3, "replication_factor": 1, "retention_ms": 604800000, "retention_bytes": -1, "cleanup_policy": "delete|compact|compact,delete",
 "max_message_bytes": 1048588, "schema": JSON Schema ładunku albo null, "dead_letter": true, "retries": 2, "retry_delay_ms": 1000,
 "state": "ok|paused|unavailable", "reject": {"percent": 10, "when": null}}
Liczbę partycji można tylko zwiększyć. dead_letter zakłada temat {temat}.DLT, retries tematy {temat}.retry-N (najwyżej 5).

arguments kolejki (RabbitMQ): x-message-ttl, x-max-length, x-max-priority (1..255, tylko classic), x-delivery-limit (tylko quorum),
x-overflow (drop-head|reject-publish|reject-publish-dlx), x-dead-letter-exchange, x-dead-letter-routing-key.
Kolejka quorum musi być durable i nie może być exclusive ani auto_delete.
Stan i odrzucenia kolejki: {"state": "ok|paused|unavailable", "reject": {"percent": 0, "when": null}}.

Generator (start_generator):
- scenario: single (1 komunikat), series (count), stream (co interval_ms, count 0 = do zatrzymania), burst (count w paczkach po burst_size).
- source template: template to dowolny JSON z {{seq}}, {{now}}, {{uuid}}, {{random}}.
- source records: object + opcjonalnie record_ids i expand, w szablonie {{record}} i {{record.pole}}.
Przykład: {"scenario": "series", "target_kind": "topic", "target": "zamowienia", "count": 20, "interval_ms": 200, "template": {"nr": "{{seq}}", "czas": "{{now}}"}}"""

_MAPPING = """\
Reguła: {"target": "ścieżka", "source": "ścieżka" | "const": wartość | "template": "{{...}} {{...}}", "transform": [{"name": "trim", "args": {}}]}
source może być listą ścieżek (np. do concat). Ścieżki kropkowe, tablice jako items[].cena.
Pętla: {"foreach": {"source": "request.body.Items", "target": "body.lines", "rules": [{"target": "sku", "source": "item.Code"}]}}
Transformacje z parametrami: list_transforms.

W połączeniu łącznika:
- request_mapping: źródła request.body.*, request.path.*, request.query.*; cele body.*, path.*, query.* operacji docelowej (parametry ścieżki są wymagane).
- response_mapping: źródła response.body.* i request.*; cele to pola odpowiedzi wystawianej operacji (bez prefiksu body).
- errors[].mapping: źródła error.status, error.message, error.body.*, request.*; cele to pola ciała błędu wystawianej operacji.
Pusta lista reguł = ciało przechodzi bez zmian."""

_CONNECTOR = """\
Łącznik: system A woła operację, którą wystawiasz (exposed), freerest mapuje żądanie, woła operację systemu docelowego (target) i odsyła odpowiedź.
{
  "name": "CRM do banku", "slug": "crm", "timeout_ms": 5000, "enabled": true,
  "safer": {"enabled": false, "retry_interval_s": 60, "max_attempts": 5},
  "exposed": {"services": [{"id": "crm-api", "slug": "klient", "name": "Klient", "kind": "rest",
     "auth": {"header": "x-crm-key", "expected": "sekret"},
     "operations": [{"id": "crm-create", "name": "Utworzenie klienta", "method": "POST", "path": "/customers", "query": [],
        "request": {"FirstName": "Jan"}, "response": {"Id": "c-1"}, "masked": ["Pesel"],
        "errors": [{"id": "crm-dup", "name": "Duplikat", "status": 409, "body": {"error": {"code": "customer.duplicate"}}}]}]}]},
  "target": {"systems": [{"id": "bank-sys", "name": "Bank", "base_url": "https://bank.example", "credential_id": "id z list_credentials albo puste"}],
     "services": [{"id": "bank", "system": "bank-sys", "slug": "bank", "name": "Bank", "kind": "rest", "base_url": "/api", "headers": {},
        "operations": [{"id": "bank-create", "name": "Nowy klient", "method": "POST", "path": "/customers", "query": [],
           "request": {"firstName": "Jan"}, "response": {"id": "c-1"}, "errors": [{"id": "bank-409", "name": "Duplikat", "status": "409"}]}]}]},
  "routes": [{"exposed_op": "crm-create", "target_op": "bank-create",
     "request_mapping": [{"target": "body.firstName", "source": "request.body.FirstName"}],
     "response_mapping": [{"target": "Id", "source": "response.body.id"}],
     "errors": [{"source": "bank-409", "target": "crm-dup", "mapping": [], "retry": {"count": 2, "backoff_ms": 100}}]}]
}
Id nadaj sam: routes odwołuje się do nich. request i response to przykłady JSON, z nich powstają pola mappingu.
Status błędu: exposed to jeden kod, target to np. "404", "4xx", "500-503". errors[].source może też być timeout, connection, other.
kind po stronie exposed: rest (method, path) | soap (usługa: namespace, soap_version 1.1|1.2; operacja: operation) |
  kafka (usługa: correlation {"header": "correlation_id"}; operacja: topic, reply_topic) | rabbit (operacja: queue, reply_queue).
kind po stronie target: rest | soap (usługa: url, namespace, soap_version; operacja: operation, action) |
  kafka (usługa: internal true albo bootstrap; operacja: topic, key, reply_topic) | rabbit (usługa: internal albo url; operacja: exchange, routing_key, reply_queue).
Zamiast reguł można podać w połączeniu request_xslt albo response_xslt: {"name": "x.xsl", "content": "..."}.
Adresy: REST /connect/{łącznik}/{usługa}{ścieżka}, SOAP POST /connect-soap/{łącznik}/{usługa}.
Mock freeresta jako cel: base_url http://localhost:8300 i usługa /mock/{system}/{usługa}.
Reguły: describe_format(mapping)."""

_PACKAGE = """\
Paczka tworzy cały system jednym krokiem (najszybsza droga przy wielu elementach):
{
  "system": {"slug": "sklep", "name": "Sklep", "description": ""},
  "objects": [{"key": "klient", "name": "Klient", "fields": [{"key": "imie", "label": "Imię", "required": true}]}],
  "services": [{"slug": "api", "type": "rest", "delay": ""}],
  "endpoints": [{"service": "api", "method": "GET", "path": "/klienci", "spec": {...describe_format(endpoint)...}}],
  "topics": ["zdarzenia", {"slug": "zamowienia", "name": "Zamówienia", "config": {"partitions": 3}}],
  "exchanges": [{"name": "sklep", "type": "topic"}],
  "queues": [{"slug": "powiadomienia", "name": "Powiadomienia", "arguments": {}}],
  "bindings": [{"exchange": "sklep", "queue": "powiadomienia", "routing_key": "zamowienie.*"}],
  "records": [{"object": "klient", "data": {"imie": "Jan"}}],
  "connectors": [...describe_format(connector)...]
}
System o tym samym slug jest zastępowany w całości. Istniejące obiekty, tematy i kolejki zostają.
Obiekt z paczki nie dostaje automatycznego CRUD. Gdy ma go mieć, wywołaj potem attach_object."""

_LINKS = """\
Adresy ekranów do odnośników w odpowiedzi:
/systemy/{system}, /systemy/{system}/uslugi/{usługa}, /systemy/{system}/uslugi/{usługa}/endpointy/{id endpointu},
/obiekty/{klucz}, /obiekty/{klucz}/rekordy, /tematy/{temat}, /kolejki/{kolejka}, /lacznik/{łącznik}, /lacznik/poswiadczenia, /paczki, /na-zywo, /ustawienia"""

FORMATS: dict[str, str] = {
    "endpoint": _ENDPOINT,
    "object": _OBJECT,
    "channels": _CHANNELS,
    "mapping": _MAPPING,
    "connector": _CONNECTOR,
    "package": _PACKAGE,
    "links": _LINKS,
}
