# R23 — appsettings

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Ustawienia aplikacji zapisywane w bazie danych, dziś jedno: host publiczny. W adresach, które freerest podaje na zewnątrz (kontrakt systemu, brokery, MCP), host publiczny zastępuje `localhost` i nazwę komputera.

## (b) Kontrakt
- **provides:** encja `AppSetting`, API: `GET /api/settings`, `PUT /api/settings`.
- **requires:** R03 (Owned, current_user).

## (c) Jak działa
1. `PUT /api/settings {"public_host": "..."}` zapisuje gołą nazwę hosta (walidacja odrzuca schemat, ścieżkę, port, spacje i dane logowania) w tabeli `app_settings` oraz ustawia nadpisanie w `app/core/config.py`.
2. `app.core.config.public_host()`: nadpisanie z bazy ma pierwszy wybór przed `FREEREST_PUBLIC_HOST`; `advertised_host()` dostaje je przed nazwą komputera.
3. Przy starcie (`lifespan`) wartość z bazy ładuje się do nadpisania, zanim wystartują brokery; zmiana hosta gdy brokery działają restartuje je.
4. Pusty host przywraca fallback: zmienna środowiskowa, potem nazwa komputera.

## (d) Granice — czego moduł NIE robi
- Nie versionuje ustawień ani nie trzyma historii: ostatnia zapisana wartość wygrywa.
- Zna tylko ustawienia aplikacji ogólnych; ustawienia systemów i obiektów mieszkają w `systems`.

## (e) Kryteria akceptacji i testy
- [x] odczyt i zapis hosta publicznego przez API, walidacja, fallback do `FREEREST_PUBLIC_HOST`
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/appsettings`

## (f) Referencje
- Pole w UI: `frontend/src/modules/shell` (ekran Ustawienia)