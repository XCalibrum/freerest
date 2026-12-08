# F02 — design_system

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.25.0 · **Źródło:** nowy

## (a) Cel
Wspólne kontrolki i układ ekranów: kafelki list, wiersze, okna, pola z zapisem w miejscu.

## (b) Kontrakt
- **provides:** `Lines` (linie SVG między `[data-field="source:…"]` a `[data-field="target:…"]`), `Icon`, `Badge`, `Button`, `IconButton`, `LinkButton`, `Pencil`, `PencilLink`, `InfoTooltip`,
  `Field`, `Area`, `TextField`,
  `SwitchField`, `ChipsSelect`, `LookupField` (typ `LookupOption`), `ToggleList`, `Page`, `Crumbs` (typ `Crumb`), `Card`, `TileGrid`,
  `Tile`, `EmptyState`, `RowList`, `Row`, `Table`, `TRow`, `Modal`, `ConfirmDialog`.

## (c) Jak działa
1. `TextField` zapisuje po `blur` albo Enter, nie w trakcie pisania (edycja w miejscu).
   Etykieta bez ołówka (ołówek to znak linku do szczegółów/edycji elementu);
   pole wyłączone ma w etykiecie kłódkę: znak, że wartość jest tylko do podglądu.
   Ołówek przy nazwie mają linki do szczegółów: `PencilLink`, `Tile` z `to` i `Row` z `to`.
2. `Field` i `Area` zapisują przy każdej zmianie, używane w formularzach okna.
3. `Page` wypełnia całą dostępną szerokość (bez limitu `max-w` i bez wyśrodkowania); przyjmuje `crumbs` (tablica `Crumb`) i renderuje `Crumbs` nad tytułem; ostatni poziom to tekst z `aria-current="page"`, wcześniejsze to linki.
4. Zakaz natywnego `<select>`: wybór przez `ChipsSelect`, a z długiej listy z serwera przez `LookupField`
   (combobox: `search(query)` daje podpowiedzi, `resolve(value)` etykietę zapisanej wartości; lista pod polem, nie nakładka).
5. `Modal` i `ConfirmDialog` na natywnym `<dialog>` (`showModal`, fokus i Escape z przeglądarki). `Modal wide`: szersze okno na dłuższe formularze.
6. Ikony to jedna mapa `PATHS` (siatka 24×24, kreska `currentColor`), bez zewnętrznej biblioteki.
7. Kolory tylko z tokenów (`bg`, `surface`, `raised`, `line`, `field`, `ink`, `muted`, `accent`, `danger`).
8. `Card` z `collapsible` zapamiętuje zwinięcie albo rozwinięcie sekcji w ciasteczku (`freerest.open.<klucz>`, pół roku, `SameSite=Lax`); bez `storageKey` stan nie jest zapamiętywany.
9. `InfoTooltip` to iconka (i) obok tytułu sekcji: po najechaniu albo focusie pokazuje ludzkie wyjaśnienie parametrów (lista `term` → `text`). `Card` przyjmuje `info` i rysuje je w nagłówku.
10. `Table`/`TRow`: tabela z nagłówkiem kolumn (`framed` — w ramce jak karta, gdy stoi prosto na tle strony) — etykieta kolumny raz na górze, a nie w każdym wierszu; wiersz klikalny, akcje w wierszu (przyciski, przełączniki) zatrzymują `stopPropagation`. `SwitchField labelVisible={false}`: etykieta tylko dla asystentów (nagłówek kolumny mówi, co to za przełącznik).

11. `Field`, `ChipsSelect`, `SwitchField`: opcjonalny `error` — komunikat walidacji z serwera pod polem i czerwona ramka (`aria-invalid` u `Field`); pola bez błędu go nie mają.

## (d) Granice
- Bez logiki biznesowej, bez wywołań API.

## (e) Testy
- `src/modules/design_system/index.test.tsx`: `TextField` (zapis po wyjściu), `Button`, `Modal`, `ChipsSelect`, `EmptyState`, `Crumbs`, `Table`, pola z błędem walidacji.
- `cd frontend && npm run test`

## (f) Referencje
- Plan realizacji: Faza 0
