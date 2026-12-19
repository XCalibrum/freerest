# R24 — agent

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.1 · **Źródło:** nowy (D42)

## (a) Cel
Wbudowany agent AI: użytkownik pisze w czacie, agent tworzy, zmienia i usuwa elementy freeresta narzędziami MCP.

## (b) Kontrakt
- **provides:** `mount(app)`, `recover()`, `shutdown()`, encje rozmów, router `/api/agent/**`.
- **requires:** `identity`, `appsettings` (`AppSetting`), `audit`. Innych modułów nie importuje: woła ich API przez ASGI.
- Silniki są równorzędne, domyślnie żaden (agent wyłączony).

## (c) Jak działa
1. `toolset/`: deklaratywna tabela narzędzi (`api_tool(grupa, nazwa, "METODA /trasa", opis, pola)`), `local.py` ma narzędzia z własną logiką.
   **Nowa trasa `/api` = nowy wpis w tabeli**, pilnuje tego `test_every_api_route_has_a_tool`. Limit 127 narzędzi.
2. `api.py`: wywołanie trasy wewnątrz procesu, więc walidacja, skutki uboczne i komunikaty są takie jak w UI.
3. `mcp.py`: `POST /mcp/agent`, dostęp tylko z przepustką (`grants.py`) ważną na czas jednej odpowiedzi. Grupy narzędzi z ustawień.
4. `engines/`: `status`, `models`, `efforts`, `command(job)`, `parse(linia)` → `Event`. `process.py` uruchamia program i zabija całe drzewo przy stop i timeout.
   `openhands.py` woła `backend/openhands_worker/worker.py` w osobnym środowisku (`npm run setup:agent`).
5. `runs.py`: odpowiedź w tle, stan na żywo w pamięci (SSE), bloki zapisywane po każdym zdarzeniu. Jedna odpowiedź na rozmowę, trzy naraz.
   Model i poziom myślenia z ostatniej wiadomości pamięta rozmowa (tylko dla tego samego silnika), puste = z ustawień.
   Sesję silnika kontynuujemy, gdy silnik jest ten sam, a w OpenHands także model i adres. Utracona: nowa sesja z historią w treści.
6. Dane: `<data_dir>/agent/rozmowy/<id>/pliki`, `sekrety` (tylko na czas odpowiedzi), `openhands` (stan SDK).

## (d) Granice i bezpieczeństwo
- Agent nie ma powłoki, zapisu plików ani internetu. Claude CLI ma tylko `Read` w katalogu rozmowy.
- Ścieżki programów wyłącznie z `FREEREST_AGENT_*`, nigdy z API: API nie ma logowania i słucha w sieci.
- Klucz API zaszyfrowany, nie wraca do UI i znika po zmianie adresu serwera. Sekrety w argumentach narzędzi są zakryte w rozmowie.
- `/api/agent/**` nie ma narzędzi: agent nie zmienia własnej konfiguracji.

## (e) Testy
- [x] `tests/test_toolset.py`, `tests/test_conversations.py` (podstawiony silnik w prawdziwym procesie), `tests/test_engines.py`
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/agent`
