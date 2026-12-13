# CHANGELOG — design_system

## 0.27.0 (2026-12-13)
- Eksport `saveOpen` (obok `readOpen`): stan zwinięcia poza `Card`.

## 0.26.0 (2026-12-13)
- Ikony `agent`, `chat`, `attach`, `stop`, `file`.

## 0.25.1 (2026-12-08)
- `Lines`: przeliczanie po faktycznej zmianie DOM i rozmiaru (`MutationObserver`, `ResizeObserver`) zamiast po kliknięciu —
  po zwinięciu i rozwinięciu karty linie nie wskazują już pustego miejsca.

## 0.25.0 (2026-12-07)
- `Lines`: właściwość `pending`, linia od źródła do kursora w trakcie łączenia.
- `Lines`: kotwica wybiera PIERWSZEGO WIDOCZNEGO kandydata `[data-field]` — ukryte wiersze w ciele zwiniętej karty
  (rozmiar 0) nie przechwytują już linii.

## 0.24.0
- `Table`: prop `framed` — samodzielna tabela na tle strony w ramce jak karta (obramowanie, tło, cień) z zacienionym nagłówkiem kolumn.

## 0.23.0
- `Modal`: prop `large` — okno prawie na cały ekran (do 80rem) na drzewa i podglądy obok siebie.

## 0.22.0
- `Pager`: stronicowanie listy (zakres „1–50 z 230”, strzałki), ukryty gdy wszystko mieści się na stronie. Teksty `common.prev`, `common.next`, `common.of`.
- `IconButton`: opcjonalne `disabled` i `className`.

## 0.21.0
- `Lines` (z modułu mapper): linie SVG między `[data-field="source:…"]` i `[data-field="target:…"]`, opcjonalnie `onClick` i próg `from="md"`.

## 0.20.0
- `LookupField` (typ `LookupOption`): pole wyboru z wyszukiwaniem — wpisany tekst odpytuje `search`, podpowiedzi pod polem (strzałki + Enter albo klik, Escape zamyka listę, nie okno), krzyżyk czyści wybór; `resolve` zamienia zapisaną wartość na etykietę. Lista w przepływie, nie nakładka — nie ucina się w `Modal`. Teksty `common.search`, `common.clear`, `common.noMatches`.

## 0.19.0
- Ikona `live` (linia pulsu) dla ekranu Na żywo.

## 0.18.0
- `Page`: nagłówek renderowany tylko, gdy ma treść (tytuł/ścieżka/podtytuł/akcje) — strony samej sekcji
  z menu (Tematy, Kolejki, Łącznik) nie powtarzają nazwy, bo menu już ją pokazuje.

## 0.17.0
- `Field`: prop `password` (pole sekretu, wartość ukryta przy wpisywaniu). Ikona `connector` (dwa węzły połączone linią) dla zakładki Łącznik.

## 0.16.0
- `Field`, `ChipsSelect`, `SwitchField`: opcjonalny prop `error` — komunikat walidacji z serwera pod polem i czerwona ramka (`aria-invalid` u `Field`); pola bez błędu są bez oznaczenia.

## 0.15.0
- `Modal`: prop `wide` — szersze okno (44rem zamiast 34rem) na dłuższe formularze; szerokość jawnie w `Modal`/`ConfirmDialog`, nie w wspólnych klasach okna.

## 0.14.0
- `Table` i `TRow`: tabela z nagłówkiem kolumn (etykieta kolumny raz na górze, a nie w każdym wierszu); wiersz klikalny, akcje w wierszu przez `stopPropagation`.
- `SwitchField`: `labelVisible` — etykieta tylko dla asystentów, przełącznik bez widocznego napisu (do kolumn tabeli).

## 0.13.0
- `InfoTooltip`: iconka (i) obok tytułu sekcji, po najechaniu albo focusie pokazuje ludzkie wyjaśnienie każdego parametru.
- `Card`: nowy prop `info` (miejsce pod `InfoTooltip` w nagłówku), ikona `info`.
- Karty konfiguracji tematu (events) i kolejki (queues) mają iconkę (i) z wyjaśnieniem parametrów po polsku i angielsku.

## 0.12.0
- Ołówek to znak linku do szczegółów/edycji elementu, nie edycji w miejscu: `Pencil` i `PencilLink` (nazwa z ołówkiem), `Tile` z `to` oraz `Row` z `to` (wiersz staje się hiperlinkiem) mają ołówek przy nazwie.
- `TextField`: etykieta bez ołówka, pole wyłączone nadal z kłódką.

## 0.11.0
- Pola wyłączone (np. usługa tylko do podglądu) wyglądają inaczej od razu: szare tło, przerywana ramka, kłódka zamiast ołówka.
- `TextField`: `rows`, `prose`, `hint`. `Tile`: `meta`. `CopyText` przeniesiony z `systems`. Ikony `lock`, `download`, `search`.

## 0.10.0
- `Card`: stan zwinięcia sekcji (`storageKey`) zapamiętywany w ciasteczku (`freerest.open.<klucz>`, pół roku, `path=/`, `SameSite=Lax`) zamiast w `localStorage`.

## 0.9.0
- `TextField`: etykieta zawsze z ikoną ołówka (olówek przy nazwie = znak, że wartość można edytować w miejscu).

## 0.8.0
- `Card`: `collapsible` (tytuł jako przycisk z `aria-expanded`, chevron), `defaultOpen`, `storageKey` (stan otwarcia w localStorage), `count` + `tone` (licznik obok tytułu), `id` (kotwica).

## 0.7.0
- Refaktor bez zmiany zachowania: `tile.tsx` (Tile, TILE_FILL) wydzielony z layout.tsx (377 → 250 linii).
- Tile: prop filled (kolor jako tło całego kafelka), eksport TILE_FILL; tokeny --c-fill-* (jasny i ciemny motyw, WCAG AA) i kolory Tailwind fill-*.

## 0.6.0
- `Page` wypełnia całą dostępną szerokość: bez `max-w-6xl` i `mx-auto`, więc dwukolumnowe ekrany wykorzystują wolne miejsce obok szyny.

## 0.5.0
- `Tile` obsługuje przeciąganie i upuszczanie: `draggable` + `onItemDragStart`/`onItemDragEnd` (elementy ciągnięte) oraz `onItemDrop` (cel upuszczenia, podświetlenie `ring` po najechaniu).

## 0.4.0
- `Crumbs` (ścieżka: `Systemy / Kamienica / Usługi / domofon`) zamiast `BackLink`; `Page` przyjmuje `crumbs`.
- Ikona `chevron` dla poziomów ścieżki; bieżący poziom oznaczony `aria-current="page"`.

## 0.3.0
- Kafelek z ikoną i lewą krawędzią w odcieniu (`Tile` `icon` i `tone`), plakietka w odcieniu obok tytułu.
- `TintColor` (niebieski, zielony, bursztynowy, fioletowy, różany) w tokenach `index.css` i `tailwind.config.ts`, plakietka `Badge tone` w tych samych odcieniach.

## 0.2.0
- Podział na `controls.tsx` (kontrolki) i `layout.tsx` (układ), barrel `index.tsx`.
- `Icon` z mapą `PATHS` (24×24, `currentColor`) i `Badge`, `Button` w wariantach primary/secondary/ghost/danger.
- `Page` z `title`, `subtitle`, `back` i `actions`, `Tile` jako kafelek klikalny (`to` albo `onClick`), `EmptyState`.
- `RowList` i `Row` do list endpointów, rekordów i logów, `Modal` z formularzem (`<dialog>` + `showModal`).
- Tokeny kolorów w `tailwind.config.ts` jako `rgb(var(--c-*) / <alpha-value>)`, motyw jasny i ciemny w `index.css`.

## 0.1.0
- Komplet basek: Page, Card, TileGrid, Button, TextField, SwitchField, ChipsSelect, ToggleList, ConfirmDialog.

