# F13 — connectors

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 1.7.0 · **Źródło:** nowy (D38)

## (a) Cel
Zakładka Łącznik (`/lacznik`): lista łączników, tablica łącznika („Wystawiasz” ↔ „System docelowy”), edytor operacji i ekran połączenia.

## (b) Kontrakt
- **provides:** `ConnectorsListPage`, `ConnectorPage`, `OperationPage`, `RoutePage`, typy `Connector`, `Contract`, `Route`, `Rule`.
- **requires:** F01, F02 (`Lines`), F12 (`ConnectorTabs`, poświadczenia), R20 (`/api/connectors/**`).

## (c) Jak działa
1. `/lacznik`: zakładki Łączniki / Poświadczenia, kafelki z folderami (`kind=connector`), „Dodaj łącznik” (nazwa, klucz, folder),
   „Importuj łącznik” (`import-modal.tsx`, `POST /api/packages/import`; ten sam klucz podmienia łącznik).
2. `/lacznik/:slug` (`board.tsx`): dwie kolumny: usługi B i systemy docelowe C (każdy system to zwijana karta z podsumowaniem
   w jednym wierszu — nazwa, licznik usług, adres · poświadczenie; edycja systemu w oknie; limit czasu nad systemami). Usługa: rodzaj, ustawienia
   (`SERVICE_FIELDS`), operacje, „Dodaj operację”. Uchwyt operacji B przeciągnięty na operację C (albo klik uchwytu i „Połącz tutaj”) tworzy
   połączenie; linie SVG (`Lines`, klik otwiera połączenie). Na wąskim ekranie zamiast linii „→ operacja C”. Ostrzeżenia z serwera pod tablicą.
3. `/lacznik/:slug/operacja/:opId` (`operation-page.tsx`): nazwa i pola rodzaju (`OPERATION_FIELDS`), adres dla A, przykłady żądania i odpowiedzi,
   błędy operacji (B: status HTTP i treść-szablon; C: status albo zakres, kod SOAP Fault), pola maskowane, test operacji C.
   Sekcje „Operacja”, „Przykłady” i błędy operacji są zwijane (chevron + `aria-expanded`, stan w ciasteczku per operacja).
4. `/lacznik/:slug/polaczenie/:opId` (`route-page.tsx`): zwijane sekcje, osobno żądanie i odpowiedź (link do F14 albo XSLT z podglądem, `mapping-card.tsx`), błędy C (+ techniczne) → błędy B liniami
   (klik-klik albo przeciąganie), ponowienia i mapowanie pól błędu (F14), tester (`POST /test/{op}`) i przebiegi (`?operation=`).
5. Karta „Safer” (`safer-card.tsx`): ustawienia (`safer`), lista odłożonych komunikatów (odświeżana co 5 s), „Ponów teraz”, „Usuń”.
6. Każda zmiana to PATCH łącznika (`data.ts`: `useConnector`), błąd walidacji serwera przy ekranie.

## (d) Granice
- Edytor mappingu to osobny moduł `mapper` (F14).

## (e) Testy
- [x] zakładki i pusty stan: `src/modules/credentials/index.test.tsx`.
- [x] `index.test.tsx`: lista i tworzenie, tablica (połączenie klik-klik i przeciąganiem, nowa usługa, poświadczenie), operacja (przykład, błąd, adres).
- [x] `errors.test.tsx`: błąd C → błąd B klik-klik, tester operacji i przebiegi tej operacji.

## (f) Referencje
- ADR D38 (`docs/ARCHITECTURE.md`).
