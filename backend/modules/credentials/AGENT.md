# R17 — credentials

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** kopia z abpm `modules/credentials` (D33)

## (a) Cel
Sejf poświadczeń do systemów docelowych łączników: sekret szyfrowany AES-256-GCM, API zwraca tylko metadane.

## (b) Kontrakt
- **provides:** `Credential`, `KINDS`, `kinds_catalog`, `create`/`get`/`update`/`rotate`/`delete`/`list_all`/`find_by_name`,
  `resolve(session, id) -> ResolvedCredential` (jedyny odczyt sekretu), port `UsageCheck` + `set_usage_checks`, `used_by`, `to_dict`,
  `apply_credential(request_kwargs, cred, client)`, `credential_headers`, `TokenCache`, `CredentialApplyError` (R18).
- **API:** `GET/POST /api/credentials`, `GET /api/credentials/kinds`, `GET/PATCH/DELETE /api/credentials/{id}`, `PUT /api/credentials/{id}/secret`.
- **requires:** R01 (`app.core.crypto`, klucz `FREEREST_SECRET_KEY` albo `var/secret.key`), R03 (`Owned`, `current_user`), R04 (`AuditLog`).

## (c) Jak działa
- Rodzaje: `api_key` (meta `location` header|query, `name`), `bearer`, `basic`, `oauth2_client_credentials` (meta `token_url`), `oauth2_jwt` (PEM bez hasła).
- Szyfrogram w `ciphertext` z kontekstem `credential:<id>`, więc nie da się go przenieść na inny rekord.
- Nazwa unikalna bez względu na wielkość liter (`credentials.name_taken`, 409).
- `PUT /secret` z pustym `secret` i tym samym rodzajem zmienia tylko meta, sekret zostaje.
- Usunięcie pyta porty `UsageCheck` (łączniki R20, podpięte w `app/wiring.py`): użyte → 409 `credentials.in_use`, `issues` = lista „kto używa”.
- Audyt: `credential.create`, `credential.rotate`, `credential.delete`, `credential.use` (bez wartości sekretu).

## (d) Granice — czego moduł NIE robi
- Nie wysyła żądań do systemów docelowych (to łączniki R20). Klient HTTP z ochroną SSRF: `app.core.outbound`.
- Sekret nie wraca z API, nie trafia do logów ani do eksportu paczki.

## (e) Kryteria akceptacji i testy
- [x] sekret nie wraca z żadnego endpointu i nie ma go jawnie w bazie
- [x] walidacja pól per rodzaj, nazwa unikalna bez względu na wielkość liter
- [x] `resolve()` zwraca `ResolvedCredential`, którego `repr` nie pokazuje sekretu
- [x] rotacja sekretu, blokada usunięcia przy użyciu
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/credentials`

## (f) Referencje
- ADR D33 w [docs/ARCHITECTURE.md](../../../docs/ARCHITECTURE.md).
