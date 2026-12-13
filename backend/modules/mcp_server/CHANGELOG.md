# CHANGELOG — mcp_server

## 0.4.2
- Opis narzędzia łącznika bierze opis operacji; bez niego, jak dotąd, opis łącznika.

## 0.4.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.4.0
- Włączanie osobno każdej usługi i kanału (`mcp_excluded`). `GET /api/mcp/**` zwraca `groups[]` zamiast `tools[]` i `headers[]` z oczekiwanymi wartościami zamiast `auth_headers[]`.

## 0.3.0
- Serwer MCP łącznika `POST /mcp/connector/{slug}`: połączone operacje REST, SOAP, temat i kolejka.

## 0.2.0
- Serwer MCP systemu `POST /mcp/system/{slug}` na SDK `mcp` 2.x, kontrola `Origin`, wywołania przez `handle_mock` i brokery.
- `GET /api/mcp/{rodzaj}/{slug}` dla UI.

## 0.1.0
- Narzędzia MCP z systemów: endpointy REST, operacje SOAP, publikacja na temat i kolejkę (D41).
