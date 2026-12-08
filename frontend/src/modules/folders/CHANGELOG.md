# CHANGELOG — folders

## 0.4.1
- Kolor kanału `webhook` (wpisy wysyłki zwrotnej w „Kto się łączy”).

## 0.4.0
- Kafelek foldera ma kolor jako tło całego kafelka (filled), wybór koloru to próbki w tym samym odcieniu.

## 0.3.0
- Zmiana kontraktu: foldery tylko dla systemów i obiektów. `useFolders` używane tylko dla `system` i `object`.

## 0.2.0
- Foldery jak inne elementy: `FolderTile` (kafelka w siatce obok zasobów, klik otwiera folder, akcje: zmiana nazwy/koloru, usunięcie) zamiast paska `FolderBar`.
- `FolderParentTile` — kafelka „poziom wyżej”; w środku foldera widać jego zawartość plus kafelkę nadrzędną.
- Drag & drop: zasób przeciągnięty na kafelkę foldera trafia do niego, upuszczony na „poziom wyżej” wychodzi z foldera.
- `Folder` z polem `parent`; `FolderPicker` pokazuje foldery ścieżką po nazwach („Bank / Oddział”).

## 0.1.0
- `useFolders(kind)`, pasek folderów z licznikiem i akcjami karty, wybór foldera w formularzu, odcień kanału.
