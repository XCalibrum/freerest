# R13 — folders

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.3.0 · **Źródło:** nowy

## (a) Cel
Porządek na listach: hierarchiczne foldery zasobów tego samego rodzaju. Foldery
systemów nie mieszają się z folderami obiektów. Topiki i kolejki nie mają folderów — żyją w kontekście systemu.

## (b) Kontrakt
- **provides:** `FolderDef`, `KINDS`, `FOLDER_COLORS`, `create_folder`, `list_folders`, `update_folder`, `delete_folder`, API `/api/folders/**`.
- **requires:** R03 (`Owned`, `current_user`), R05/R06/R11/R12 (zdjęcia referencji przy usunięciu foldera).

## (c) Jak działa
1. Folder ma `kind` (`system`, `object`; dawne `topic`/`queue` usuwa migracja przy starcie), `slug` unikalny w obrębie rodzaju, kolor z `FOLDER_COLORS` i `parent` (slug foldera-nadrzędnego tego samego rodzaju, pusty = katalog główny).
2. Zasób wskazuje folder przez własne pole `folder` (slug). Pusty `folder` to brak grupy.
3. Ustawienie `parent` wymaga istnienia rodzica tego samego rodzaju; odrzucenie przypisania foldera do siebie samego albo do własnego potomka (pętla).
4. `delete_folder` zdejmie oznaczenie ze wszystkich zasobów tego rodzaju, które go wskazywały, a jego podfoldery przenosi na poziom wyżej (`parent` staje się pusty).

## (d) Granice
- Folder nie grupuje zasobów różnych rodzajów.
- Hierarchia tylko w obrębie jednego rodzaju; brak pętli (walidacja przy zmianie `parent`).

## (e) Kryteria akceptacji i testy
- [x] utworzenie foldera rodzaju, lista po rodzaju, unikalny slug w obrębie rodzaju
- [x] `parent` widoczny w odpowiedzi, rodzic musi istnieć, pętla odrzucona
- [x] usunięcie foldera zdejmuje go z zasobów, a podfoldery przenosi na poziom wyżej
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/folders`

## (f) Referencje
- Plan realizacji: agregacja zasobów w foldery (żądanie użytkownika po widoku 0.2.0)
- Żądanie użytkownika: foldery pokazywane jak inne elementy, z poziomem nadrzędnym i przenoszeniem elementów przez drag & drop
