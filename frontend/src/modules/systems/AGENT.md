# F04 — systems

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.20.0 · **Źródło:** nowy

## (a) Cel
Ekrany systemów, usług i endpointów oraz tester wykonywania żądań do mocków; ekran systemu zarządza też przypiętymi obiektami (D22) i pokazuje, kto się z systemem łączy.

## (b) Kontrakt
- **provides:** `SystemsListPage`, `SystemDetailPage`, `ServiceDetailPage`, `EndpointEditor`, `Tester`, `useSystems`, typy `SystemDef`/`Service`/`Endpoint`/`ChannelDef`/`Access`/`ActivityItem`.
- **requires:** F01, F02, F09 (foldery), F16 (`McpCard`); `useSystems` współdzielony z `events` i `queues`.

## (c) Jak działa
1. Kafelki systemów z opisem, ikoną i odcieniem kanału; lista bez własnego nagłówka (menu boczne mówi, gdzie jesteś — nagłówek pojawia się dopiero w otwartym folderze), okno twórcze z folderem.
2. Ekran systemu (`/systemy/:sysSlug`, `system-page.tsx`) czytany z góry na dół, jedna kolumna:
   **„Co wystawia freerest”** (`exposure.tsx`) — pasek podsumowania (REST/SOAP/Kafka/RabbitMQ z liczbą punktów wejścia, linki do sekcji),
   potem sekcja per protokół: usługa = karta z pełnym adresem (`api_base` + `base_url`, przycisk „Kopiuj”), pochodzeniem
   („z obiektu X” / „własna”) i stanem awarii; endpoint = wiersz `METODA | ścieżka | klucz → co publikuje | awaria` (klik = edytor).
   Kafka i RabbitMQ: adres brokera (albo „bez brokera — HTTP API”), temat/kolejka z partycjami albo exchange → klucz, DLT/DLQ jako plakietka,
   stan, adresy HTTP publikuj/czytaj do skopiowania. Niżej „Dane (obiekty)” (co wystawia każdy obiekt), „Kto się łączy” i „Konfiguracja”.
   Akcje w nagłówku: Dodaj usługę / kanał / obiekt, usuń system (`ConfirmDialog`).
3. Ekran usługi (`/systemy/:sysSlug/uslugi/:svcSlug`): typ usługi, opis, delay, karta „Stan działania” (`fault-card.tsx`, W5), lista endpointów w wierszach, tester.
4. Edytor endpointu to podwidok `/systemy/:sysSlug/uslugi/:svcSlug/endpointy/:epId` (nowy endpoint = `.../endpointy/nowy`); metoda/ścieżka/auth/delay + katalog bindingów (klik = kopiowanie placeholdera), usunięcie po potwierdzeniu.
5. „Dodaj obiekt” na ekranie systemu: okno z `ChipsSelect` spośród obiektów jeszcze nieprzypiętych → `POST /api/systems/{slug}/objects`; odpięcie pary jest na ekranie obiektu; `useSystems` pobiera wykaz systemów raz.
6. `Tester`: dobór endpointu (domyślnie pierwszy z listy, także ten dołożony po starcie ekranu), parametry z `{x}`, nagłówek auth, ciało JSON, wynik z statusem i czasem.

## (d) Granice
- Nie zna treści paczek instalacyjnych.

## (e) Testy
- [x] `src/modules/systems/index.test.tsx`: lista systemów z API, zmiana nazwy i usunięcie systemu, edytor endpointu pod zagnieżdżoną trasą
- [x] `src/modules/systems/system-page.test.tsx`: kontrakt systemu — adresy, klucz, publikacje, awarie, DLT/DLQ, brokery
- [x] `src/app.test.tsx`: cała aplikacja — dodanie systemu, usługi i endpointu, zapis i wywołanie mocka w testerze
- Komenda: `cd frontend && npm run test`

## (f) Referencje
- Plan realizacji: Faza 2, D17, D18
