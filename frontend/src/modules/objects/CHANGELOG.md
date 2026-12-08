# CHANGELOG — objects

## 0.16.0
- Klucz (nazwa w API) istniejącego pola edytowalny w oknie pola; zmiana idzie najpierw przez `POST /api/objects/{id}/fields/{klucz}/rename` (migracja na serwerze), potem zapis pól. Okno ostrzega, że własne zachowania, generatory i mapowania trzeba poprawić ręcznie.
- „Ustaw zawartość komunikatu”: drzewo relacji pokazuje etykiety pól referencji i nazwy obiektów (klucz API obok, mniejszy); okno duże (`Modal large`).
## 0.15.0
- Zawartość komunikatu w głąb (`message-editor.tsx`): okno „Ustaw zawartość komunikatu” z drzewem relacji rozwijanym poziom po poziomie (do 5, jak backend) i podglądem JSON komunikatu liczonym z definicji pól. Zaznaczenie głębszej relacji włącza drogę do niej, odznaczenie zdejmuje gałąź; powrót z listy do rekordu nadrzędnego (`order-product.order` pod `order`) wyłączony; „lista w liście” oznaczona.
- Karta „Relacje”: zamiast kolumny przełączników — podsumowanie drzewa komunikatu (`MessageSummary`) i przykład `?expand=` z zapisanych ścieżek (do skopiowania).

## 0.14.0
- Sekcja „Relacje” na ekranie obiektu (`relations.tsx`): relacje do przodu i wsteczne z liczebnością i linkiem do obiektu docelowego, przykład `?expand=`, wybór relacji niesionych w komunikatach tematów i kolejek (`publish_expand`; w systemie tylko podgląd).
- Karta „Relacje”: kolumna „W komunikatach” z przełącznikiem przy każdej relacji zamiast osobnej listy „nazwa → obiekt”; każda relacja opisana zdaniem (`describeRelation`), np. „rekordy X, których pole Y wskazuje na ten rekord”. Ten sam opis pod przełącznikami „Pokaż relacje” w rekordach (`ToggleList` z `hint`).
- Okno pola referencji: „Nazwa relacji wstecznej” (`reverse_name`).
- Rekordy: przełączniki „Pokaż relacje” rozwijają je w tabeli (`?expand=`); relacje wsteczne jako dodatkowe kolumny (liczba i etykiety). Edycja rekordu z rozwiniętą relacją zapisuje id.
- Nowe pole bez nazwy: komunikat w oknie zamiast błędu z serwera; pole referencji bez nazwy dostaje klucz obiektu docelowego (np. `client`).

## 0.13.0
- Pole referencji w formularzu rekordu to lookup (`LookupField`) zamiast pola na surowe id: szuka rekordów wskazanego obiektu (`?q=`), pokazuje je etykietą (pole-identyfikator i pola wyszukiwane, inaczej pierwsze jawne pole tekstowe; id jako podpowiedź) i zapisuje id wybranego rekordu. Przy edycji etykieta wybranej wartości z `GET /api/objects/records/{id}`.

## 0.12.0
- Rekordy jako tabela (kolumny = pola obiektu) zamiast zrzutu JSON w wierszu; kolumna akcji (edycja/usunięcie); wartości logiczne jako Tak/Nie, puste jako kropka, obiekty jako JSON.
- Usunięcie rekordu potwierdzone `ConfirmDialog`; po usunięciu ostatniego rekordu na stronie cofa się o jedną stronę.
- Paginacja: numer bieżącej strony między „Poprzednie" i „Następne".
- Błędy walidacji przy zapisie rekordu podświetlane per pole: czerwona ramka i komunikat pod polem (`error` z design_system), komunikat znika po zmianie wartości w tym polu.
- Ekrany obiektu i rekordów na całą szerokość `Page` (usunięte `max-w-5xl`): nagłówek z akcjami i karta wypełniają dostępne miejsce.

## 0.11.0
- „Identyfikator w adresie” na polu: lista pól to tabela z kolumnami (pole | identyfikator | edycja/usunięcie) — etykieta raz w nagłówku kolumny, a nie powtórzona przy każdym polu; przełącznik w wierszu ustawia i zdejmie identyfikator (włączenie od razu unikalne, jeden zapis), ten sam przełącznik w oknie pola. Dodatkowa sekcja nad listą pól usunięta.
- W widoku systemu (tylko podgląd) bez przełącznika: plakietka wskazuje pole-identyfikator.
- Okno edycji pola szersze (`Modal wide`) — formularz z regułami i picklistą bez ściśnięcia.

## 0.10.0
- Przełącznik „Wyszukiwane w adresie” per pole (`searchable`) w oknie pola i plakietka „szukane”. Wartości takich pól wchodzą w złożony adres wyszukiwania mocków REST: `/{obiekt}/{kod}/{nazwa}` (kolejność pól = kolejność wartości). W „Udostępnionych interfejsach” wiersz „wyszukiwanie” z pełnym adresem do skopiowania.

## 0.9.0
- Typ „picklista”: klucze dodawane pojedynczo (Enter albo przycisk, usuwanie krzyżykiem) i przełącznik „Lista zamknięta”. Formularz rekordu dla otwartej picklisty pozwala wpisać inną wartość. Typy pól z polskimi nazwami.
- Wybór „Identyfikator w adresie” (pole albo wewnętrzne id) nad listą pól i przełącznikiem w oknie pola (włączenie ustawia pole jako unikalne), plakietka przy polu i informacja w udostępnionych interfejsach.
- Pola obiektu edytowane każde osobno w oknie (`FieldModal`) z regułami walidacji. Nazwa i opis zapisują się w miejscu na ekranie obiektu. Nowy obiekt tworzy okno na wykazie (w bieżącym folderze), bez wyboru folderu w edycji.
- Obiekt w systemie: „Udostępnione interfejsy” jako pełne adresy do skopiowania (`ObjectInterfaces`), bez środkowego bloczka obiektu z polami.
- `ObjectFormPage` przekierowuje na ekran obiektu (stare adresy `/nowy` i `/edytuj`).

## 0.8.0
- Refaktor bez zmiany zachowania: `object-page.tsx` (ObjectDetailPage) i `form-page.tsx` (ObjectFormPage) wydzielone z index.tsx (615 → 172 linie).
- Typ pola json w formularzu definicji; wartości obiektowe w edytorze rekordu jako JSON.

## 0.7.0
- Lista obiektów bez nagłówka „Obiekty” (menu boczne pokazuje pozycję); nagłówkiem jest tylko nazwa otwartego foldera.

## 0.6.0
- M2M (D22): typ `ObjectDef.systems: string[]` zamiast pojedynczego `system`; na kafelku listy plakieta z joinem slugów systemów.
- Ekran obiektu: chipy przypiętych systemów i przycisk „Odepnij” (potwierdzany `ConfirmDialog`) dla każdej pary; tworzenie obiektu jest już tylko globalne (`/obiekty/nowy`), trasy per-system usunięte z `App.tsx`.
- Formularz bez `SystemPicker` (system nadaje przypięcie, nie tworzenie).

## 0.5.0
- Edycja rekordów: klik wiersza (lub ołówek) otwiera okno z polami wypełnionymi wartościami rekordu, zapis to `PATCH /api/objects/records/{id}`; pola zamaskowane nie wchodzą w treść żądania (backend scala przez merge).

## 0.4.0
- Wykaz obiektów jak przeglądarka plików: foldery to kafelki obok obiektów (klik otwiera), w środku kafelka „poziom wyżej”; przeciągnięcie obiektu na kafelkę foldera przypina folder, upuszczenie wyżej zdejmuje.

## 0.3.0
- Formularz i szczegóły jeżdżą po ścieżce (`Crumbs`: Obiekty → nazwa → „Dodaj obiekt”), bez linku „Wróć”.

## 0.2.0
- Kafelki z opisem i liczbą pól, pasek folderów nad wykazem, tworzenie w oknie, wybór foldera w formularzu.

## 0.1.0
- Kafelki obiektów, formularz definicji z polami, szczegóły z rekordami i dodawaniem rekordu.
