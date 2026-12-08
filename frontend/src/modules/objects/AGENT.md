# F03 — objects

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.15.0 · **Źródło:** nowy

## (a) Cel
Ekrany definicji obiektów i ich rekordów (stan mocków). Obiekt jest systemowo-neutralny, przypięty do 0..N systemów.

## (b) Kontrakt
- **provides:** `ObjectsListPage`, `ObjectFormPage` (tworzenie i edycja), `ObjectDetailPage` (rekordy, chipy systemów, odpięcie pary).
- **requires:** F01 (shell), F02 (design_system), F09 (foldery).

## (c) Jak działa
1. Lista kafelków z nazwą, opisem, liczbą pól i plakitą z joinem slugów `systems`; lista bez własnego nagłówka (menu boczne mówi, gdzie jesteś — nagłówkiem jest tylko nazwa otwartego foldera); dodanie w oknie z formularzem.
2. Formularz obiektu to podwidok ze ścieżką (`Crumbs`: Obiekty → nazwa → „Dodaj obiekt”); nazwa, folder i pola w kafelkach, zapis przyciskiem w nagłówku; bez wyboru systemu (system nadaje przypięcie z ekranu systemu).
3. Rekordy: tabela (kolumny = pola obiektu) z paginacją i numerem strony; formularz pól wg definicji, wartości maskowane po stronie API.
   Klik wiersza (lub ołówek) otwiera okno edycji: formularz wstępnie wypełniony polami niezmaskowanymi,
   zapis to `PATCH /api/objects/records/{id}` (backend scala zmianę z resztą rekordu — zamaskowanej wartości nie odkrywamy).
   Błędy walidacji z serwera podświetlone per pole: czerwona ramka i komunikat pod polem (`error`), znika po zmianie wartości w tym polu;
   usunięcie rekordu potwierdzone `ConfirmDialog`.
   Pole referencji to `LookupField`: szuka rekordów wskazanego obiektu (`GET /api/objects/{ref}/records?q=`), etykieta rekordu
   z pola-identyfikatora i pól wyszukiwanych (inaczej pierwsze jawne pole tekstowe), zapisuje id rekordu.
4. Pola na szczegółach obiektu to tabela (`Table`/`TRow`): kolumny nazwa (z typem i plakietami) | „Identyfikator w adresie" | edycja/usunięcie;
   przełącznik w wierszu ustawia i zdejmie identyfikator (włączenie od razu unikalne, jeden zapis), ten sam przełącznik jest w oknie pola.
   W widoku systemu (read-only) bez przełącznika: plakietka wskazuje pole-identyfikator.

5. Relacje (`relations.tsx`, `useRelations`): `GET /api/objects/{key}/relations`; karta „Relacje” z opisem `describeRelation` i sekcją „W komunikatach” (drzewo `publish_expand`).
   Okno „Ustaw zawartość komunikatu” (`message-editor.tsx`): drzewo relacji w głąb (`MAX_DEPTH` = 5, jak w backendzie), relacje i definicje obiektów
   docelowych wczytywane leniwie; zapis wysyła same liście ścieżek. Powrót z listy do rekordu nadrzędnego jest wyłączony (pętla), podgląd JSON to szkielet z pól.
   w rekordach `ToggleList` „Pokaż relacje” dokłada `?expand=` do listy.

## (d) Granice
- Nie zna systemów ani runtime.

## (e) Kryteria akceptacji i testy
- [x] `src/modules/objects/index.test.tsx`: lista z mock API (nazwa i opis w kafelku)
- [x] `src/modules/objects/index.test.tsx`: edycja rekordu z okna — PATCH tylko pól niezmaskowanych
- [x] `src/modules/objects/index.test.tsx`: pole referencji jako lookup — wyszukanie, wybór, zapis id
- [x] `src/modules/objects/index.test.tsx`: rekordy w tabeli (kolumny = pola), błąd walidacji per pole, usunięcie po potwierdzeniu
- [x] `src/modules/objects/relations.test.tsx`: komunikat w głąb (zamówienie → pozycje → produkt) z podglądem, odznaczenie gałęzi, podgląd w systemie, rozwijanie w tabeli rekordów
- Komenda: `cd frontend && npm run test`

## (f) Referencje
- Plan realizacji: Faza 1, D14 (foldery)
