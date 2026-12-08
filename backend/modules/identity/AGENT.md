# R03 — identity

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Tożsamość i uprawnienia w trybie stub: każdy to „admin”, ale cała aplikacja już przez to przechodzi.

## (b) Kontrakt
- **provides:** `Owned` (baza encji: `id`, `owner_id`), encja `User`, `current_user`, `require(uprawnienie)`, `ADMIN_ID`.
- **requires:** core (db).

## (c) Jak działa
1. `current_user` zwraca stub użytkownika admin (bez bazy, bez logowania).
2. `require("x.y")` to fabryka zależności, która na start zawsze przepuszcza.
3. Encje biznesowe dziedziczą `Owned`: mają `owner_id` ustawiany z `current_user`.

## (d) Granice — czego moduł NIE robi
- Nie zna logowania, JWT, ról. Nie zna mocków.

## (e) Kryteria akceptacji i testy
- [x] `current_user` zwraca admina, `require` przepuszcza
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/identity`

## (f) Referencje
- Plan realizacji: Faza 0, p. 3
