# F01 — shell

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.13.0 · **Źródło:** nowy

## (a) Cel
Układ aplikacji: zwijana szyna po lewej bez górnego paska, motyw jasny/ciemny i tryb zaawansowany.

## (b) Kontrakt
- **provides:** `AppShell`, `SettingsPage` (`extra` — karty modułów), `AdvancedOnly`, `useAdvancedView`, `NAV_SECTIONS`, `NAV_ITEMS`, `MenuItem`, `MenuSection`, `LogoMark`.

## (c) Jak działa
1. Stan `advanced`, `dark` i widoczności opcjonalnych pozycji menu (`showOptional`) w kontekście, zapisane w `localStorage`.
2. `AdvancedOnly` ukrywa dzieci, gdy tryb zaawansowany wyłączony.
3. Menu w sekcjach `NAV_SECTIONS` (Usługi, Brokerzy, Integrator, Asystent, System) stoi po lewej: zwinięte do samych ikon (`w-14`, tytuły sekcji zastępuje linia), rozwinięte z opisem (`w-56`), stan w `localStorage`. `NAV_ITEMS` = płaska lista pozycji.
4. Poniżej 768 px szyna schodzi do szuflady, otwieranej znakiem menu; Escape i Tab krążą w menu.
5. Logo (znak plus napis) w menu, przełączniki motywu i trybu zaawansowanego w Ustawieniach.
6. Pozycje `optional` w `NAV_ITEMS` (Paczki, Łącznik) są domyślnie ukryte; przełączniki „Menu Paczki” i „Menu Łącznik” w Ustawieniach je pokazują lub chowają, adresy `/paczki*` i `/lacznik*` nadal działają wpisane wprost.
7. Ekran Ustawienia na całą dostępną szerokość, bez limitu `max-w`, tak jak `Page` z `design_system`.
8. Pole „Host publiczny": wartość z `GET /api/settings`, zapis po wyjściu z pola (`PUT /api/settings`); puste = fallback do `FREEREST_PUBLIC_HOST` albo nazwy komputera.
9. Numer wersji na dole menu (link do Ustawień) i karta „O programie” (`about.tsx`) z `GET /api/about`. Bez odpowiedzi backendu nie pokazują się.

## (d) Granice
- Nie zna treści modułów biznesowych.

## (e) Testy
- `cd frontend && npm run test` → `src/modules/shell/index.test.tsx`: zwijanie szyny z zapisem stanu, motyw ciemny na `<html>`, tryb zaawansowany, ukryte domyślnie menu Paczki i Łącznik oraz ich włączanie w Ustawieniach, szuflada z Escape i powrotem fokus, pole hosta publicznego (ładowanie z backendu, zapis po wyjściu z pola, komunikat błędu walidacji).

## (f) Referencje
- Plan realizacji: Faza 0
