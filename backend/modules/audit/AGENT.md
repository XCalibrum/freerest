# R04 — audit

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Dziennik zdarzeń aplikacji: kto i co zmienił, z maskowaniem danych wrażliwych po stronie wołającego.

## (b) Kontrakt
- **provides:** `log_action(session, action, details)`, `recent(session, limit)`, encja `AuditLog`, API `GET /api/audit`.
- **requires:** R03 (Owned, current_user).

## (c) Jak działa
1. `log_action` dopisuje wpis `{action, details}` i commituje.
2. `recent` zwraca wpisy od najnowszego, z limitem.
3. Format akcji: `<zasób>.<akcja>` (np. `object.create`).

## (d) Granice — czego moduł NIE robi
- Nie filtruje po użytkowniku, nie anonimizuje (to robienie po stronie wołającego przez `redact`).

## (e) Kryteria akceptacji i testy
- [x] zapis i odczyt wpisu przez API
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/audit`

## (f) Referencje
- Plan realizacji: Faza 0, p. 3
