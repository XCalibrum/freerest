# R20 — connectors

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 1.5.0 · **Źródło:** nowy (D31, D32, D36–D38)

## (a) Cel
Łącznik (D38): para systemów. System A woła operację, którą **wystawiasz** (B, freerest), B mapuje żądanie, woła operację
**systemu docelowego** (C) i odsyła A przemapowaną odpowiedź albo błąd C przemapowany na błąd B.

## (b) Kontrakt
- **provides:** `ConnectorDef`, `ConnectorRun`, `create`/`get`/`update`/`remove`/`duplicate`/`list_all`, `record_run`/`list_runs`,
  `contract`, `to_dict`, `warnings`, `credential_usage` (port `UsageCheck` sejfu), `run_operation`, `Outbound`, `on_event`/`on_message`, `authorized`, `soap_inbound`, `XmlBody` (R22), pole `mcp_enabled`.
- **API:** `GET/POST /api/connectors`, `GET/PATCH/DELETE /api/connectors/{id|slug}`, `POST /{ref}/duplicate`, `GET /{ref}/runs?operation=&only_errors=`,
  `GET /{ref}/contract` (adresy operacji B), `GET /{ref}/mapping/{op}/{zadanie|odpowiedz|blad}?index=`, `POST /{ref}/test/{op}`, `POST /{ref}/test-target/{op}`.
- **Wystawienie (D31/D38):** `/connect/{łącznik}/{usługa}/{ścieżka}` (REST, `router_inbound.py`), `POST /connect-soap/{łącznik}/{usługa}` (SOAP).
- **requires:** R01 (`outbound`), R03, R07 (`record_access`), R06 (`public_base`), R09 (`render_request`, `parse_response`), R11 (`publish_event`, `EventLog`), R12 (`publish_message`, `publish_to_exchange`, `QueueMessage`), R09 (`wrap_envelope`), R17 (`Credential`, `resolve`, `apply_credential`), R19.

## (c) Jak działa
- `exposed.services[]` (B), `target.systems[] {id, name, base_url, credential_id}` i `target.services[]` (C, `system` = id systemu; `targets.py`). Usługa `{id, slug, name, kind,
  ...konfiguracja, operations[]}`; slug unikalny po swojej stronie, id nadawane przy zapisie (`spec.py`).
  - B rest: `auth {header, expected}`; operacja `method`, `path` (`{param}`), `query[]`. B soap: `namespace`, `soap_version`; operacja `operation`.
    B kafka/rabbit: `correlation {header|field}`; operacja `topic`/`reply_topic` albo `queue`/`reply_queue`.
  - C rest: `base_url` (pusty albo względny = od adresu systemu), `headers`; operacja `method`, `path`, `query[]`. C soap: `url`, `namespace`, `soap_version`; operacja `operation`, `action`.
    C kafka: `internal`/`bootstrap`, `headers`; operacja `topic`, `key`, `reply_topic`. C rabbit: `internal`/`url`; operacja `exchange`, `routing_key`, `reply_queue`.
  - Operacja: `description` (opcjonalny, trafia do opisu narzędzia MCP), `request`, `response` (przykłady JSON), `errors[] {id, name, status, body, fault_code?}` (B: kod HTTP; C: „404”, „4xx”, „500-503”), `masked[]`.
- `routes[]`: jedno połączenie na operację B `{exposed_op, target_op, request_mapping, response_mapping, errors[] {source, target, mapping, retry?}}`.
  Połączenia do usuniętych operacji i mapowania nieistniejących błędów znikają przy zapisie.
- Pola mappingu (`shapes.py`) z przykładów (`infer_schema`): źródło żądania `request.{body,path,query}`, cel `{body, path, query}` (parametry ścieżki C
  wymagane); odpowiedź: `response.body.*` + `request.*` → odpowiedź B; błąd: `error.{status,message,outcome,body,fault}` + `request.*` → treść błędu B.
- Potok (`engine.py`): operacja B → połączenie → mapping żądania (bez reguł: ciało, path i query bez zmian) → C (`spec.target_config`, parametry ścieżki
  jako `{{target.path.x}}`) → odpowiedź albo błąd: dopasowanie błędu C (`errors.classify`), wpis mapowania (`retry`), status z błędu B, treść z reguł albo
  przykładu B jako szablonu; bez wpisu D36. `ConnectorRun.operation`, ostatnie 500 przebiegów na łącznik, maskowanie `masked[]` i źródeł mappingu.
- XSLT (`xml_mapping.py`, D40): `routes[].request_xslt|response_xslt {name, content}` zastępuje reguły danego kierunku.
- Transporty (`transports/`): `TargetResult.outcome` z D36, nagłówki uwierzytelniające w krokach zakryte (`***`).
- Wejście `kafka`/`rabbit` (`listeners.py`): operacje B słuchające na kanale, odpowiedź na kanał odpowiedzi operacji z `correlation_id`, bez kanału błąd do DLT/DLQ.
- Safer (`safer.py`, D43): `ConnectorDef.safer {enabled, retry_interval_s, max_attempts}` (domyślnie wyłączony). Dotyczy tylko wejścia z tematu/kolejki
  (REST/SOAP dostają od razu 502/504). Wynik `timeout`/`connection` odkłada komunikat do `connector_safer` zamiast zgubić; błąd zwrócony przez C idzie zwykłą drogą.
  Pętla w tle (`start_safer`, co 2 s) ponawia od najstarszego; dopóki najstarszy nie przejdzie, nowe komunikaty łącznika stają za nim (kolejność).
  Po `max_attempts` próbach wpis ma stan `failed`: zostaje do ręcznego „Ponów”/usunięcia i nie blokuje następnych. Kolejka Rabbit: komunikat jest `acked`, trzyma go safer.
  API: `GET /{ref}/safer`, `POST /{ref}/safer/{id}/retry`, `DELETE /{ref}/safer/{id}`, `DELETE /{ref}/safer?state=failed`.
- Stara tabela `connector_defs` (v1) usuwana przy starcie (`app/core/db.py`, `OBSOLETE_TABLES`).

## (d) Granice — czego moduł NIE robi
- Jedna operacja B woła jedną operację C. Bez orkiestracji wielu wywołań C w jednym połączeniu, bez circuit breakera i limitów.

## (e) Kryteria akceptacji i testy
- [x] `test_crud.py`: CRUD, id/slug usług i operacji, walidacja per rodzaj, połączenia do usuniętych operacji znikają, mapowania błędów, 409 poświadczenia, adresy, plan mappingu i ostrzeżenia
- [x] `test_engine.py`: mappingi z parametrem ścieżki, przejście bez reguł, błąd C → błąd B (przykład i reguły), ponowienia, błędy techniczne, SOAP Fault po kodzie, brak połączenia
- [x] `test_targets.py`, `test_xslt.py`: wiele systemów docelowych, XSLT w obie strony, blokada DTD i importów, maskowanie XML
- [x] `tests/test_connector_example.py` (`-m acceptance`): paczka `sklep-zaplecze`
- [x] `test_safer.py`: odłożenie, ponowienie, kolejność, `failed`, ręczne ponowienie, Rabbit, walidacja
- [x] `test_inbound.py`, `test_async_inbound.py`: REST/SOAP end-to-end z mockiem `klienty`, tematy i kolejki
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/connectors`

## (f) Referencje
- ADR D31, D32, D36–D38 (`docs/ARCHITECTURE.md`).
