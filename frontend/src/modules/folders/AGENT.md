# F09 — folders

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.4.0 · **Źródło:** nowy

## (a) Cel
Porządek na listach: foldery pokazane tak samo jak inne elementy (kafelki w siatce),
z poziomem nadrzędnym do nawigacji i przenoszeniem zasobów przez drag & drop.

## (b) Kontrakt
- **provides:** `FolderTile`, `FolderParentTile`, `FolderForm`, `FolderPicker`, `folderPath`, `useFolders(kind)`, `CHANNEL_TONE`, typ `Folder` (z `parent`).
- **requires:** F02 (kontrolki, `Tile` z obsługą przeciągania i upuszczania), R13 (`/api/folders/**`).

## (c) Jak działa
1. `useFolders(kind)` pobiera foldery jednego rodzaju; wykaz pokazuje je jako kafelki obok zasobów, zasób bez foldera widać tylko w katalogu głównym.
2. Kliknięcie kafelki foldera otwiera go: w środku widać podfoldery, zasoby foldera i kafelkę „poziom wyżej”; klik kafelki nadrzędnej cofa o poziom.
3. Zasób przeciągnięty na kafelkę foldera trafia do niego (`PUT` z nowym `folder`), upuszczony na „poziom wyżej” wychodzi do foldera nadrzędnego albo na górę.
4. Akcje kafelki foldera: zmiana nazwy i koloru (okno), usunięcie (potwierdzenie). „Nowy folder” tworzy folder wewnątrz otwartego.
5. `FolderPicker` wybiera folder ścieżką po nazwach („Bank / Oddział”), z opcją „Bez folderu”; `CHANNEL_TONE` wiąże kanał z odcieniem.

## (d) Granice
- Widok nie miesza folderów różnych rodzajów; drag & drop tylko w obrębie bieżącego widoku.

## (e) Kryteria akceptacji i testy
- [x] kafelka foldera z licznikiem, klik otwiera folder, w środku widać zawartość i poziom nadrzędny
- [x] przeciągnięcie zasobu na kafelkę foldera przypina go, upuszczenie wyżej odpina
- [x] zmiana nazwy i usunięcie foldera po potwierdzeniu, wybór foldera ścieżką w formularzu
- Komenda: `cd frontend && npm run test`

## (f) Referencje
- Plan realizacji: agregacja zasobów w foldery (żądanie użytkownika po widoku 0.2.0)
- Żądanie użytkownika: foldery jak inne elementy + parent do nawigacji + drag & drop elementów
