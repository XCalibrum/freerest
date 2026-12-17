# CHANGELOG — shell

## 0.13.1
- `shared/api`: metoda żądania normalizowana do wielkich liter, a GET/HEAD bez ciała — wcześniej `fetch` odrzucał takie wywołanie i UI pokazywało mylące „brak połączenia z serwerem”.

## 0.13.0
- Menu: sekcja „Asystent” z pozycją „Agent AI”.

## 0.12.0
- Numer wersji na dole menu i karta „O programie” w Ustawieniach (wersja, historia zmian, licencja) z `GET /api/about`.

## 0.11.0
- Ustawienia: pole „Host publiczny" (`GET/PUT /api/settings`) — host, pod którym inne maszyny sięgają do freerest; zastępuje `localhost` i nazwę komputera w kontraktach, brokerach i MCP.

## 0.10.0
- Nowe logo FreeRest z pakietu `calibrum-logo/freerest-logo`: `LogoMark` w menu renderuje `public/brand/freerest-app-icon.svg` zamiast wcześniejszego inline-SVG (API komponentu bez zmian).
- Favicon i apple-touch-icon wskazują na `public/brand/freerest-favicon.ico` / `freerest-app-icon.png` (wcześniej favicon był inline data-URI w `index.html`).

## 0.9.0
- `SettingsPage({ extra })`: miejsce na karty modułów (z `App` trafia tam `BrokersCard`).
- Kolejność sekcji menu: **Usługi**, **Brokerzy**, **Integrator**, **System** (ostatnia); „Paczki” przeniesione z sekcji Usługi do System (Ustawienia, Na żywo, Paczki).
- Pozycja „Łącznik” (`/lacznik`) w menu domyślnie ukryta tak jak „Paczki”: w Ustawieniach doszedł przełącznik „Menu Łącznik”, stan w `freerest.nav.connector`.
- Kontekst ustawień: zamiast `showPackages`/`setShowPackages` ogólna para `showOptional`/`setShowOptional` dla wszystkich opcjonalnych pozycji menu (stan w `localStorage` per pozycja).

## 0.8.0
- Menu podzielone na sekcje: **System** (Ustawienia, Na żywo), **Usługi** (Systemy, Obiekty, Import, Paczki), **Brokerzy** (Kolejki, Tematy), **Integrator** (Łącznik).
- Zwinięta szyna pokazuje sekcje jako linie zamiast tytułów; pozycja `optional` (Paczki) ukrywa całą sekcję, gdy nie ma w niej widocznych pozycji.
- Nowe eksporty `NAV_SECTIONS` / `MenuSection`; `NAV_ITEMS` zostaje jako płaska lista pozycji.

## 0.7.0
- Menu: pozycja „Na żywo” (`/na-zywo`, ikona `live`) po Kolejkach — strumień publikacji na wszystkie kanały (F15).

## 0.6.0
- Menu: pozycja „Łącznik” (`/lacznik`, ikona `connector`) przed „Import”.

## 0.5.0
- Ustawienia: wybór języka (polski, angielski). Zmiana przerysowuje szynę i bieżący ekran.

## 0.4.0
- Pozycja `Paczki` w menu domyślnie ukryta; w Ustawieniach doszedł przełącznik „Menu Paczki” (stan w `localStorage`), adresy `/paczki*` działają bez zmian.

## 0.3.0
- Ekran Ustawienia na całą dostępną szerokość: bez `max-w-2xl` i `mx-auto`, tak jak `Page` z `design_system`.

## 0.2.0
- Szyna zwijana (ikona ↔ ikona+opis, stan w `localStorage`), na wąskim ekranie szuflada z Escape i krążącym Tabem.
- Znak aplikacji (`LogoMark`) z napisem w menu, punkty menu z ikonami z `Icon`.
- `NAV_ITEMS` we wnętrzu modułu: `AppShell` nie przyjmuje już listy `items`.
- Przełączniki motywu i trybu zaawansowanego na ekranie Ustawienia.
- Fokus wraca na znak menu po zamknięciu szuflady, dlatego znak menu stoi stało, a znika tylko menu.

## 0.1.0
- Układ aplikacji, menu, kontekst trybu zaawansowanego i motywu, ekran Ustawienia.

