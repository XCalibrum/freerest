# F15 — live

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy

## (a) Cel
Ekran „Na żywo” (menu): wspólny podgląd publikacji na tematy Kafki i kolejki RabbitMQ oraz zdarzeń samych brokerów.

## (b) Kontrakt
- **provides:** `LivePage`, `mergeEntries`, `matchesEntry`, `tLogMessage`, typ `LiveEntry`.
- **requires:** F01, F02. **api_requires:** R21 (`/api/live/stream`), R11/R12 (listy kanałów do mapy systemów).

## (c) Jak działa
1. `EventSource("/api/live/stream")`; ponowne połączenie i dociągnięcie brakujących robi przeglądarka (`Last-Event-ID`).
2. Najnowsze na górze, do 1000 wierszy. „Wstrzymaj” zbiera nowe w tle (licznik), „Wznów” je wkleja; „Wyczyść widok” czyści tylko ekran.
3. Filtr: rodzaj (komunikaty / zdarzenia brokera), broker (chip), system kanału (z `/api/topics` i `/api/queues`), tekst w kanale/kluczu/routingu/źródle/kliencie/treści/payloadzie; rutyna protokołu (DEBUG) za przełącznikiem „Szczegóły protokołu”.
4. Zdarzenie brokera: poziom (ostrzeżenie/błąd), treść, klient; rozwinięcie pokazuje szczegóły. Klik w wiersz komunikatu: link do ekranu kanału (`/tematy/…`, `/kolejki/…`), źródło, nagłówki, sformatowany payload.
5. Treść zdarzeń brokerów backend loguje po polsku (język źródłowy); przy UI EN znane frazy zamienia `tLogMessage` (`log-en.ts`), nieznane zostają po polsku. Wyszukiwanie trafia też w przetłumaczony tekst.

## (d) Granice
- Nie publikuje i nie konsumuje; nie czyta logów kanałów z bazy (tylko bufor R21).

## (e) Testy
- [x] `src/modules/live/index.test.tsx`: oba brokery, filtry, rozwinięcie z linkiem, wstrzymanie/wznowienie, scalanie bez duplikatów, zdarzenia brokera z przełącznikiem DEBUG i filtrem rodzaju.
- [x] `src/modules/live/index.test.tsx`: UI EN zdarzenia brokerów po angielsku + wyszukiwanie po tłumaczeniu; `tLogMessage` (PL bez zmian, EN frazy brokerów).
