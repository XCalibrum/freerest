# F12 — credentials

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** abpm `CredentialsPage`, `CredentialForm`, `credentialKinds` (przepisane na design_system freerest)

## (a) Cel
Ekran Poświadczenia w zakładce Łącznik (`/lacznik/poswiadczenia`): lista, dodanie per rodzaj, zmiana sekretu, usunięcie.

## (b) Kontrakt
- **provides:** `CredentialsPage`, `ConnectorTabs` (zakładki Łączniki / Poświadczenia), `useCredentials`, typy `Credential`, `CredentialKind`, `KindInfo`.
- **requires:** F01, F02, R17 (`/api/credentials/**`).

## (c) Jak działa
1. Lista jako `RowList`: nazwa, rodzaj, „sekret zapisany, niewidoczny”, „Użyte przez”, data rotacji. Sekret nigdy nie wraca z API.
2. „Dodaj poświadczenie” w nagłówku otwiera `Modal`: nazwa, rodzaj (`ChipsSelect`), pola rodzaju z `GET /api/credentials/kinds` (etykiety w `cred.field.*`), sekrety jako pola typu password.
3. „Zmień sekret” (ikona kłódki w wierszu) otwiera okno z samymi polami sekretu (`PUT /{id}/secret`).
4. Usunięcie przez `ConfirmDialog`. 409 `credentials.in_use` pokazuje `ErrorNote` z listą „kto używa”.
5. Błędy pól z `issues` serwera (`secret.token: …`) pod właściwym polem.

## (d) Granice
- Bez folderów poświadczeń (kolumna `folder` jest w API, UI jej nie pokazuje).

## (e) Testy
- [x] `src/modules/credentials/index.test.tsx`: dodanie bearer, sekret nie na liście, 409 przy usuwaniu używanego, zakładki.

## (f) Referencje
- ADR D33 w [docs/ARCHITECTURE.md](../../../../docs/ARCHITECTURE.md).
