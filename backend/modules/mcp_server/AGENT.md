# R22 — mcp_server

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.4.0 · **Źródło:** nowy (D41)

## (a) Cel
Systemy i łączniki freerest jako serwery MCP dla agentów AI.

## (b) Kontrakt
- **provides:** `system_tools`, `McpTool`, `mount(app)`, router `GET /api/mcp/{system|connector}/{slug}`.
- **Wystawienie:** `POST /mcp/system/{slug}` i `/mcp/connector/{slug}` (Streamable HTTP). Wyłączony (`mcp_enabled`, łącznik także `enabled`) albo brak: 404.
- **requires:** R06 (definicje, `body_fields`, `public_base`), R07 (`handle_mock`, `record_access`), R09, R11, R12, R19 (`infer_schema`), R20 (`run_operation`, `authorized`, `soap_inbound`), SDK `mcp>=2,<3`.
- Nazwa modułu to `mcp_server`, bo `mcp` myliłby się z pakietem SDK.

## (c) Jak działa
1. `system_tools.py`: narzędzia liczone z definicji przy każdym zapytaniu, bez tabeli i cache. DLT, DLQ i retry pominięte.
2. REST: parametry ścieżki, query i nagłówków (bez nagłówka auth) na górze, ciało w `body`. SOAP: pola w `body`.
3. `naming.py`: `[a-zA-Z0-9_-]`, 64 znaki, skrót ze źródła przy kolizji i skróceniu.
4. `server.py`: SDK `Server` z dynamiczną listą narzędzi. Menedżer sesji na żądanie, więc bez `lifespan`. Klienci 2026-07-28 i starsi.
   Ustalenia SDK: adres w `ctx.request.path_params`, nagłówki i klient w `ctx.request`. Ochrona DNS rebinding SDK wyłączona
   (`Host` bywa nazwą, IP albo FQDN), zamiast niej `Origin` musi wskazywać ten komputer albo być pusty.
5. `calls.py`: nagłówki klienta idą do mocka bez zmian (auth literalny), `source="mcp"`, wpis `record_access` `kind="mcp"`.
   Błąd mocka i brokera to `is_error`, błąd protokołu tylko dla nieznanego narzędzia.
6. `connector_tools.py` / `connector_calls.py`: tylko operacje z połączeniem. REST i SOAP przez `run_operation(source="mcp")`,
   kafka i rabbit to publikacja na kanał wejściowy operacji (łącznik słucha jak zawsze).
7. Wybór: `mcp_excluded` systemu (`service:{slug}`, `topic:{slug}`, `queue:{slug}`) i łącznika (`service:{id}`).
   Wyłączone nie ma na liście i nie da się wywołać. Nowa usługa jest włączona. Nazwy narzędzi nie zależą od wyboru.

## (d) Granice
- Bez konsumpcji z kanałów, resources, prompts, stdio i OAuth.

## (e) Testy
- [x] `tests/test_tools.py`, `tests/test_server.py`, `tests/test_connector.py` (klient z SDK przez ASGI)
- [x] `tests/test_mcp_acceptance.py` (`-m acceptance`): prawdziwy serwer, klient nowy i starszy
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/mcp_server`

## (f) Referencje
- ADR D41 (`docs/ARCHITECTURE.md`).
