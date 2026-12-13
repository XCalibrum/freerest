# freerest

[![wersja](https://img.shields.io/badge/wersja-0.0.2-c0392b)](CHANGELOG.md)

Mocki systemów do testów integracyjnych: testowana aplikacja woła REST i SOAP freerest, czyta i pisze
topiki Kafki i kolejki RabbitMQ zamiast prawdziwych dostawców.

- **Systemy i obiekty** — obiekt przypięty do systemu sam wystawia REST i SOAP CRUD oraz temat i kolejkę (z DLT/DLQ).
  Ekran systemu pokazuje kontrakt: każdy adres REST/SOAP/Kafka/RabbitMQ do skopiowania.
- **Import definicji** — OpenAPI 3.x / Swagger 2.0 (JSON, YAML), WSDL 1.1 (SOAP 1.1 i 1.2), AsyncAPI 2.x/3.0.
  Kontrakt z definicji zostaje (nazwy pól, statusy, kształt odpowiedzi). Próbki: `backend/modules/openapi/tests/samples/`.
- **Bindowanie** — odpowiedzi i payloady z `{{request.path|query|header|body.*}}`, `{{record.*}}`, `{{now}}`, `{{uuid}}`, `{{seq}}`.
- **Stany awarii** — usługa lub endpoint: niedostępna (503), timeout, zerwane połączenie, opóźniona, permanentny błąd (500);
  kanały: wstrzymane albo niedostępne.
- **Generator** — pojedynczy komunikat, seria, strumień, burst; z szablonu albo z rekordów obiektu; postęp i stop.
- **freerest jest brokerem Kafki i RabbitMQ** — zwykły klient łączy się wprost (natywny protokół Kafki na :9092, AMQP 0-9-1
  na :5672), bez dockera. Kafka: partycje po kluczu (murmur2), offsety, retencja/compact, grupy konsumentów z lagiem i rebalansem,
  retry i DLT, replay. Rabbit: exchange direct/topic/fanout/headers, bindingi, argumenty `x-*`, prefetch, ack/nack, DLQ z `x-death`,
  potwierdzenia wydawcy, replay, purge. To samo jest dostępne przez HTTP API kanałów i UI.
- **Kto się łączy** — wywołania REST/SOAP, publikacje i konsumenci kanałów per system.
- **Na żywo** (menu) — jeden strumień z obu brokerów: każda publikacja na temat/kolejkę i zdarzenia samych brokerów
  (połączenia klientów, deklaracje, consume, nack, grupy i rebalans, błędy); rutyna protokołu (Fetch, Heartbeat, ack)
  za przełącznikiem „Szczegóły protokołu”.

Dokumentacja: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (decyzje), karty `AGENT.md` w katalogach modułów,
[docs/CLOUDFLARE.md](docs/CLOUDFLARE.md) (wystawianie freeresta przez Cloudflare Tunnel po polsku i angielsku).
Testy akceptacyjne: `pytest -m acceptance`.

## Uruchomienie

```
npm run setup   # venv backendu + node_modules frontendu
npm run dev     # API http://localhost:8300, UI http://localhost:5190
```

API słucha na wszystkich interfejsach (`FREEREST_BIND_HOST=0.0.0.0`), więc mocki REST/SOAP woła każdy w sieci.
Kontrakt systemu podaje adresy z nazwą komputera zamiast `localhost` (inną nazwę/IP ustawia pole Host publiczny w Ustawieniach albo `FREEREST_PUBLIC_HOST`).
Na Windows otwórz port 8300 w zaporze, np. `New-NetFirewallRule -DisplayName freerest -Direction Inbound -Protocol TCP -LocalPort 8300 -Action Allow`.
### Brokery wbudowane

| Broker | Adres dla klienta | Konfiguracja |
|--------|-------------------|--------------|
| Kafka | `bootstrap.servers = <nazwa-komputera>:9092` | `FREEREST_KAFKA_PORT` (0 = wyłączony) |
| RabbitMQ | `amqp://guest:guest@<nazwa-komputera>:5672/` (vhost `/`) | `FREEREST_AMQP_PORT`, `FREEREST_AMQP_USER`, `FREEREST_AMQP_PASSWORD` |

Dokładne adresy są w sekcjach Kafka i RabbitMQ na ekranie systemu. Z innych maszyn otwórz w zaporze także 9092 i 5672.
Jeśli port jest zajęty (np. przez Kafkę/Rabbita z dockera), API działa dalej, a ekran systemu pokazuje powód.
Tematy i kolejki zadeklarowane klientem (AdminClient, `queue.declare`) pojawiają się na ekranie systemu w karcie
„Kanały utworzone przez klientów” — stamtąd przypina się je do systemu.

Sprawdzone klienty: aiokafka, librdkafka (confluent-kafka), aio-pika, pika. Ograniczenia: bez transakcji Kafki i AMQP,
bez kompresji snappy/lz4/zstd (gzip działa), bez SASL/TLS i wielu vhostów, jeden broker (node 0).

## Łącznik (integrator)

freerest może też pośredniczyć: system A woła freerest (B), freerest mapuje żądanie, woła system C i odsyła A
przemapowaną odpowiedź albo przemapowany błąd. Zakładka **Łącznik** w menu: Łączniki i Poświadczenia.

| Pojęcie | Opis |
|---------|------|
| Łącznik | para systemów (D38): **Wystawiasz** (Twoje usługi i operacje) ↔ **System docelowy** (prawdziwy system, jego usługi i operacje, poświadczenie). Operację B łączysz z operacją C linią na tablicy łącznika |
| Wystawiasz (B) | usługi REST `/connect/{łącznik}/{usługa}/{ścieżka}` (literał nagłówka auth), SOAP `POST /connect-soap/{łącznik}/{usługa}`, temat Kafka albo kolejka RabbitMQ freerest (odpowiedź na temat/kolejkę odpowiedzi z `correlation_id`) |
| System docelowy (C) | REST, SOAP 1.1/1.2, Kafka i RabbitMQ (wbudowany broker freerest albo zewnętrzny, opcjonalnie request-reply) |
| Mapping | per połączenie: żądanie, odpowiedź i błędy; reguły `source`/`const`/`template` z transformacjami i `foreach`, edytor drag & drop na polach z przykładów JSON operacji |
| Błędy C | błędy operacji C (status, zakres, kod SOAP Fault) i techniczne (`timeout`, `connection`, inny) mapowane liniami na błędy B, z ponowieniami; bez mapowania 504 `connector.timeout`, 502 `connector.unreachable`, 502 `connector.upstream_error` |

Poświadczenia (`api_key`, `bearer`, `basic`, OAuth2 client credentials i JWT) są szyfrowane AES-256-GCM kluczem
`FREEREST_SECRET_KEY` (co najmniej 32 znaki) albo plikiem `var/secret.key` tworzonym przy pierwszym użyciu.
Rotacja klucza: nowy w `FREEREST_SECRET_KEY`, stare w `FREEREST_SECRET_KEY_PREVIOUS` (po przecinku). Sekret nie wraca z API,
nie trafia do przebiegów ani do eksportu paczki (tam tylko nazwa i rodzaj poświadczenia).

Ruch wychodzący do C: `FREEREST_OUTBOUND_ALLOW_LOOPBACK` (domyślnie `true`, freerest to narzędzie testowe),
`FREEREST_OUTBOUND_ALLOW_PRIVATE` (domyślnie `true`), `FREEREST_OUTBOUND_DENY_NETS` i `FREEREST_OUTBOUND_ALLOW_HOSTS` (listy po przecinku).
Metadane chmury (169.254.0.0/16) są zawsze zablokowane. Limit odpowiedzi 5 MB, bez śledzenia przekierowań.

Przykład: paczka **integrator-demo** (po paczce „Klienci” i poświadczeniu bearer „Bank API (demo)”):

```bash
curl -X POST http://localhost:8300/connect/crm/klient/customers -H "x-crm-key: sf-demo-123"   -H "content-type: application/json" -d '{"FirstName":"Jan","LastName":"Kowalski","Pesel__c":"90010112345"}'
# → 201 {"Id": "...", "Status": "ACTIVE"}, przebieg z krokami w zakładce łącznika
```

Ograniczenia: jedna operacja systemu docelowego na operację, którą wystawiasz (bez orkiestracji), bez XSLT/JSONata, bez mTLS i SASL SCRAM/TLS do zewnętrznej Kafki,
bez circuit breakera i limitów szybkości.

## Serwer MCP dla agentów AI

Każdy system i łącznik można wystawić jako serwer MCP. Na jego ekranie włącz **Serwer MCP** i skopiuj adres albo
konfigurację klienta (albo **Kopiuj komplet informacji**: adres, nagłówki, konfiguracja i lista
narzędzi w jednym tekście, razem z wartościami nagłówków z definicji). Serwer jest domyślnie wyłączony. Po włączeniu wystawia wszystko, a każdą usługę, temat
i kolejkę możesz osobno wyłączyć przełącznikiem na tej samej karcie.

| Co | Adres | Narzędzia |
|----|-------|-----------|
| System | `http://<nazwa-komputera>:8300/mcp/system/{system}` | endpointy REST, operacje SOAP, publikacja na tematy i kolejki systemu |
| Łącznik | `http://<nazwa-komputera>:8300/mcp/connector/{łącznik}` | operacje „Wystawiasz”, które mają połączenie |

- Wywołanie narzędzia działa jak żądanie HTTP: te same awarie, opóźnienia, walidacja, publikacje i przebiegi łącznika.
- Nagłówki uwierzytelniające ustawia klient MCP. freerest nie dopisuje ich po swojej stronie, więc da się sprawdzić także 401.
- Publikacja na temat i kolejkę kończy się po przyjęciu przez broker. Odpowiedzi asynchroniczne nie wracają do narzędzia.
- **Włączony serwer może wywołać każdy, kto widzi port 8300**, a łącznik użyje wtedy swojego poświadczenia do systemu
  docelowego (tak samo jak przez `/connect/**`). Serwer nie ma własnego logowania.
- Przeglądarka z obcej strony jest odrzucana po nagłówku `Origin`. Klienci spoza przeglądarki go nie wysyłają.

## Agent AI

W menu **Agent AI** jest czat: piszesz, co ma powstać albo się zmienić, dodajesz pliki (OpenAPI, WSDL, AsyncAPI, CSV, JSON,
obrazy), a agent wykonuje to na freereście. Widać każde działanie z argumentami i wynikiem, a odpowiedź można zatrzymać.
Agent jest domyślnie wyłączony. Silnik wybiera się w **Ustawieniach**, w karcie Agent AI:

| Silnik | Co przygotować na komputerze z freerestem |
|--------|-------------------------------------------|
| Claude CLI | zainstalowane i zalogowane `claude` (`claude auth login`) |
| API zgodne z OpenAI (OpenHands) | `npm run setup:agent` (osobne środowisko `backend/.venv-openhands`), potem w karcie adres API, model i klucz |

- **Model i poziom myślenia** wybierasz przy polu wiadomości, osobno dla każdej rozmowy. Wartości domyślne są w karcie.
- Wszystko, co da się zrobić w aplikacji, agent ma jako narzędzia MCP: systemy, endpointy, obiekty, rekordy, tematy, kolejki,
  generator, łączniki, paczki i ustawienia. Grupy narzędzi można wyłączyć w karcie.
- Agent nie ma powłoki, zapisu plików ani internetu, działa tylko na freereście.
- **Z włączonego agenta może korzystać każdy, kto widzi port 8300**, na koszt Twojego konta albo klucza API. freerest nie ma logowania.
- Treść rozmowy, pliki i odczytane dane trafiają do dostawcy wybranego modelu. Z lokalnym serwerem zgodnym z OpenAI zostają u Ciebie.
- Inne położenie programów: `FREEREST_AGENT_CLAUDE_PATH` i `FREEREST_AGENT_OPENHANDS_PYTHON` w `.env`.

## Testy

| Co | Komenda |
|----|---------|
| Wszystko (pytest + vitest) | `npm run test` |
| Lint (ruff check/format, tsc) | `npm run lint` |
| Pakiet akceptacyjny W1–W7 i Łącznik | `cd backend && .venv/Scripts/python -m pytest -m acceptance` |
| Moduł backendu | `cd backend && .venv/Scripts/python -m pytest modules/<moduł>` |
| Import formatów (próbki) | `cd backend && .venv/Scripts/python -m pytest modules/openapi` |
| Brokery na prawdziwych klientach | `cd backend && .venv/Scripts/python -m pytest modules/kafka_wire modules/amqp_wire` |
| Frontend | `cd frontend && npm run test` |

Testy brokerów uruchamiają serwer Kafki/AMQP na wolnym porcie i łączą się prawdziwymi bibliotekami klienckimi
(zależności deweloperskie: aiokafka, confluent-kafka, aio-pika, pika); stan jest w bazie SQLite w pamięci.

## Wersje

Numer wersji liczy się z liczby commitów: start 0.0.1, co 10 commitów rośnie trzecia liczba, co 100 druga,
co 1000 pierwsza. Historia zmian po polsku i angielsku jest w [CHANGELOG.md](CHANGELOG.md), a w aplikacji
numer widać na dole menu i w Ustawieniach (karta „O programie”).

## Licencja

freerest został dostarczony przez **Calibrum**. Kod jest udostępniony na licencji [Apache 2.0](LICENSE):
możesz go pobierać, używać, zmieniać i rozpowszechniać, także komercyjnie.

Warunek: każda kopia i wersja pochodna, którą rozpowszechniasz, musi zachować informację z pliku
[NOTICE](NOTICE), że oprogramowanie dostarczyła Calibrum, razem z plikiem [LICENSE](LICENSE).
Zmienione pliki oznacz informacją o wprowadzeniu zmian.
