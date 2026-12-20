# CHANGELOG — connectors

## 1.5.0
- Safer: pole `safer {enabled, retry_interval_s, max_attempts}` i tabela `connector_safer`. Komunikat z tematu/kolejki, którego nie da się
  przekazać, bo system docelowy jest niedostępny (`timeout`, `connection`), jest odkładany i ponawiany po kolei; po `max_attempts`
  próbach zostaje jako `failed` do ręcznej decyzji. API `GET/DELETE /{ref}/safer`, `POST /{ref}/safer/{id}/retry`, `DELETE /{ref}/safer/{id}`.

## 1.4.0
- Operacja ma opcjonalne pole `description` (do czego służy).

## 1.3.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 1.3.0
- Pole `mcp_excluded`: usługi B wyłączone z serwera MCP (API, paczka, kopia).

## 1.2.0
- Pole `mcp_enabled` (API, paczka; kopia łącznika ma wyłączone): operacje B jako serwer MCP (D41).
- Publiczne `authorized`, `soap_inbound`, `XmlBody`: wejście operacji B wspólne dla HTTP i MCP (`inbound.py`).

## 1.1.0 (2026-12-07)
- Wiele systemów docelowych (`target.systems[]`: adres bazowy i poświadczenie per system, D39). Stary zapis czytany jako jeden system.
- XSLT per kierunek połączenia (`request_xslt`, `response_xslt`) i podgląd `POST /api/connectors/{ref}/xslt/{op}/{strona}` (D40).
- Maskowanie pól także w kopertach XML w krokach przebiegu.

## 1.0.0
- **Łącznik v2 (D38, zastępuje D30):** łącznik to para systemów. `exposed.services[]` (Wystawiasz, B) i `target.services[]`
  (System docelowy, C, z `credential_id`), usługi `rest|soap|kafka|rabbit` z operacjami, `routes[]` łączą operację B z operacją C.
  Operacja ma przykłady `request`/`response`, `errors[]` i `masked[]`; bez osobnych schematów (pola z przykładów, `shapes.py`).
- Błędy C → błędy B (`errors.py`): błąd C dopasowany po statusie/zakresie (i kodzie SOAP Fault) albo techniczny
  (`timeout`/`connection`/`other`), mapowany na błąd B (status z błędu B, treść z reguł albo z przykładu jako szablonu), `retry` na mapowaniu.
- Mapping żądania daje `{body, path, query}` dla C (parametry ścieżki C jako `{{target.path.x}}`); bez reguł wejście przechodzi bez zmian.
- Adresy: `/connect/{łącznik}/{usługa}/{ścieżka}`, `POST /connect-soap/{łącznik}/{usługa}` (operacja z koperty).
- API: `GET /{ref}/mapping/{op}/{zadanie|odpowiedz|blad}`, `POST /{ref}/test/{op}`, `POST /{ref}/test-target/{op}`, `GET /{ref}/runs?operation=`,
  `GET /{ref}/contract` → adresy wszystkich operacji B. `ConnectorRun.operation`.
- Tabela `connectors`; stara `connector_defs` (v1) i jej przebiegi usuwane przy starcie (`app/core/db.py`).

## 0.7.0
- `packaging.py`: łączniki w paczce bez sekretów (poświadczenie jako `{name, kind}`), import z dopasowaniem poświadczenia po nazwie,
  brak poświadczenia = łącznik wyłączony z ostrzeżeniem. `Packager` realizuje port `packages.ConnectorPackager` (podpięty w `wiring.py`).

## 0.6.0
- Wejście z tematu i kolejki (D37, `listeners.py`): słuchacze publikacji `events`/`queues` podpięte w `wiring.py`. Komunikat → `run_connector`
  → wynik albo zmapowany błąd na temacie/kolejce odpowiedzi z tym samym `correlation_id` (nagłówek albo pole). Bez kanału odpowiedzi
  błąd idzie do `{temat}.DLT` albo dead-letteringu kolejki. Łącznik konsumuje komunikat z kolejki (`acked`). Działa też dla
  natywnych klientów (kafka_wire, amqp_wire). Publikacje łącznika mają źródło `connector:{slug}` (bez pętli).

## 0.5.0
- Wystawienie na B (D31): `/connect/{api}/{ścieżka}` (dobór po `base`, metodzie i szablonie ścieżki, literał nagłówka auth → 401,
  404 brak trasy, 405 inna metoda, nagłówek `X-Correlation-Id`) i `POST /connect-soap/{łącznik}` (koperta `{operacja}Response`,
  błąd zawsze `soap:Fault`, D19). Wpis w „Kto się łączy” jako `connector`. Tester `POST /api/connectors/{ref}/test`.

## 0.4.0
- Potok `run_connector` (`engine.py`): walidacja wejścia wg `request_schema` (400 `connector.bad_request` z `issues`), mapping żądania,
  wywołanie C, mapping odpowiedzi, wyłączony łącznik = 503 `connector.disabled`, zapis przebiegu z krokami.
- Polityka błędów (`errors.py`, D36): reguły `when` (outcome, status 404/4xx/500-503, fault_code, body_predicate), `retry`
  (count, backoff_ms, only_idempotent; tylko timeout, connection i wskazane statusy), `respond` (status, code, message z `error.*`,
  mapping albo passthrough). Domyślne 504 `connector.timeout`, 502 `connector.unreachable`, 502 `connector.upstream_error`.
- Maskowanie w krokach: nagłówki auth, pola `masked`/`format: password` ze schematów i pola celu mapowane z nich.

## 0.3.0
- Transporty Kafka i RabbitMQ (D32, D37): wbudowany broker freerest (`publish_event`, `publish_message`/`publish_to_exchange`,
  bez sieci) albo zewnętrzny (aiokafka z SASL PLAIN z `basic`, aio-pika z potwierdzeniem wydawcy). Wynik 202 z `messageId`,
  odrzucenie brokera = `http_error` z kodem (404, 312 NO_ROUTE), request-reply z `correlation_id`/`reply_to`, brak odpowiedzi = `timeout`.
  Klienci zewnętrzni cache'owani per adres, zamykani w `lifespan` (`close_clients`). `aiokafka` i `aio-pika` to teraz zależności runtime.

## 0.2.0
- Transporty do C: port `TargetTransport`, wynik `TargetResult` (D36). REST: adres z szablonu (wartości kodowane), nagłówki
  i query z szablonów, poświadczenie, klasyfikacja ok/http_error/timeout/connection/invalid_response. SOAP 1.1/1.2: koperta,
  `SOAPAction` albo `action`, Fault → `soap_fault`. `POST /api/connectors/{ref}/test-target` (Test połączenia).

## 0.1.0
- Model łącznika i przebiegu, walidacja konfiguracji wystawienia (REST/SOAP/Kafka/Rabbit) i celu, API CRUD, duplikat,
  przebiegi z retencją 500, kontrakt wystawienia (D31), użycie poświadczeń (409 przy usunięciu), ostrzeżenia pokrycia mappingów.
