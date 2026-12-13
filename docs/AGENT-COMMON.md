# AGENT-COMMON — wspólne ustalenia dla agentów

Jedno miejsce reguł powtarzalnych. Karty modułów (`AGENT.md`) tylko się tu odwołują.
Źródło decyzji: [`ARCHITECTURE.md`](ARCHITECTURE.md).

## 1. Praca nad modułem

1. Jedno zadanie = jeden moduł. Czytasz: kartę `AGENT.md` modułu, sekcje *provides* modułów
   z *requires* i ten plik. Nie wczytujesz całej aplikacji ani całego planu.
2. Zależności muszą mieć `status` DONE w swoim `manifest.json`.
3. Ukończenie = dowody: testy modułu zielone, lint czysty, commit.
4. Zmiana kontraktu (`provides`) = bump `version` w `manifest.json` + wpis w `CHANGELOG.md` modułu.
5. Po DONE: aktualizacja `status` w `manifest.json`.

6. **Wersja z liczby commitów** (`backend/app/versions.json`, `scripts/version.mjs`): start 0.0.1, co 10 commitów
   rośnie trzecia liczba, co 100 druga, co 1000 pierwsza. Gdy commit, który robisz, ma numer podzielny przez 10
   (`npm run version` pokazuje, czy brakuje wpisu), dopisz przed nim wpis z całego progu, dla użytkownika:
   `node scripts/version.mjs stamp --pl "co się zmieniło" --en "what changed"`. Skrypt sam przepisuje
   `CHANGELOG.md` i plakietkę w `README.md`, nie edytuj ich ręcznie. `npm run lint` tego pilnuje.

## 2. Granice modułów

- Moduł importuje inne moduły **tylko przez ich `__init__.py`** (publiczne API).
  Wyjątki: `modules.<x>.deps` oraz `router` podpinany w `app/main.py`.
  Regułę i brak cykli sprawdza `backend/tests/test_architecture.py`.
- Zależności „w górę” idą przez **porty** (`typing.Protocol`) wstrzykiwane w `backend/app/wiring.py`.
- Encje modułu w `<moduł>/models.py`, eksportowane w `__init__`. Rejestracja tabel: import modeli
  w `backend/app/models.py`, tworzone przy starcie (`init_db`).
- Encje biznesowe dziedziczą `modules.identity.Owned` (`owner_id`), endpointy zależą od `current_user`.

## 3. Nazewnictwo

| Element | Konwencja |
|---|---|
| moduł backend | `backend/modules/<nazwa_snake>/` |
| moduł frontend | `frontend/src/modules/<nazwa_snake>/` |
| klucze błędów / issues | `<moduł>.<przyczyna>` (np. `objects.key_taken`) |
| akcje audytu | `<zasób>.<akcja>` (np. `object.create`, `mock.call`) |
| zmienne środowiskowe | `FREEREST_<NAZWA>` |

## 4. Błędy i komunikaty

- Backend zgłasza `DomainError` / `ValidationFailed` (`app/core/errors.py`): `code`, `message` (ludzki, PL).
- Format odpowiedzi błędu mocka i API: `{"error": {"code", "message", "issues"?}}`.
- Nigdy stacktrace ani surowe wyjątki w API i UI.
- **Styl tekstów** (UI, komunikaty, dokumentacja): bez myślnika „—” i bez średnika łączącego zdania.
  Dwa zdania rozdzielasz kropką, wyjaśnienie dajesz po dwukropku.

## 5. Dane wrażliwe

- Wartości pól oznaczonych `masked` trafiają do RequestLog i audytu przez `app.core.redaction.mask`.

## 6. Testy

- Backend: `pytest` (asyncio_mode=auto), fixtures w `backend/tests/fixtures.py` (`db`, `client`).
  Testy modułu w `<moduł>/tests/`, nazwy `test_<co>_<kiedy>`.
- Frontend: Vitest + Testing Library, `src/test/utils.tsx` (`renderApp`), pytania po rolach/etykietach.
- Komendy: `npm test` / `npm run lint` z katalogu głównego.
- Porty między modułami podpina `configure_wiring()` w `create_app()` (`backend/app/main.py`), nie tylko w `lifespan` —
  testy API (`tests/fixtures.py`, `ASGITransport`) nie uruchamiają `lifespan`.
- Schemat bazy bez Alembica: nowe kolumny dodaje przy starcie `add_missing_columns()`, usunięte z modelu kolumny
  i zbędne wiersze sprząta `drop_obsolete()` (`app/core/db.py`, lista `OBSOLETE_COLUMNS`/`OBSOLETE_ROWS`) — test w `tests/test_migrations.py`.
- Zadania w tle (generator) używają własnej sesji z `app.core.db.holder`; w testach wszystkie sesje dzielą jedno połączenie
  SQLite w pamięci, więc nie odpytuj API w trakcie działania zadania.

## 7. UX

- Układ bez górnego paska: logo w szynie po lewej (zwijana do samych ikon), przełączniki (motyw, widok zaawansowany) w Ustawieniach.
- Listy = kafelki identycznych wymiarów (`TileGrid`), krótkie wykazy i logi = wiersze (`RowList`, `Row`).
- Tworzenie z przyciskiem „Dodaj…” w nagłówku ekranu, formularz w oknie (`Modal`), bez formularzy wklejonych w listę.
- Edycje wielopolowe to podwidoki z `Crumbs` (ścieżka nad tytułem), akcje w prawym górnym rogu.
- Pusty stan zawsze z `EmptyState`, bez opisów ekranów. `ConfirmDialog` tylko dla operacji nieodwracalnych.
- Pola zapisują się po zmianie lub wyjściu z pola, bez osobnych podwidoków na jedno ustawienie.
- Zakaz natywnego `<select>`: wybór przez `ChipsSelect` z `design_system`.
- Widok zaawansowany tylko przez `AdvancedOnly` / `useAdvancedView` z `modules/shell`.
- Teksty UI przez `t("klucz")` (`shared/i18n.ts`), ikony z mapy `Icon`, bez zewnętrznych bibliotek.

## 8. Zasady treści

- Jeden agent naraz, zadania krótkie: punkty z kryteriami, ścieżki plików, komendy weryfikacji.
- Plik modułu do ok. 300 linii, karta `AGENT.md` do ok. 70 linii.
