# F16 — mcp

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (D41)

## (a) Cel
Włączenie serwera MCP systemu albo łącznika i dane potrzebne do podłączenia agenta AI.

## (b) Kontrakt
- **provides:** `McpCard` (`kind`, `slug`, `watch`, `suspended`), `clientConfig`, `handover`, typy `McpServer`, `McpGroup`, `McpKind`.
- **requires:** F02. API R22, zapis `mcp_enabled` przez R06 i R20.

## (c) Jak działa
1. Karta sama czyta `/api/mcp/{rodzaj}/{slug}` i zapisuje przełącznik. Zmiana `watch` odświeża listę narzędzi.
2. Adres i konfiguracja tylko przy włączonym serwerze. Usługi i kanały (z przełącznikami) także przy wyłączonym.
3. „Do przekopiowania” (`handover.ts`): komplet informacji (adres, nagłówki z wartościami, konfiguracja,
   włączone narzędzia) albo sama konfiguracja. Podgląd tekstu, gdy schowek jest niedostępny.

## (d) Granice
- Neutralność: żadnych poleceń ani nazw konkretnego dostawcy klienta AI.
- Nie wywołuje narzędzi i nie edytuje ich nazw ani opisów.

## (e) Testy
- [x] `index.test.tsx`: włączenie i wyłączenie, konfiguracja, obecność na ekranach systemu i łącznika
- Komenda: `cd frontend && npm run test`

## (f) Referencje
- ADR D41 (`docs/ARCHITECTURE.md`).
