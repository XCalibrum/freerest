# CHANGELOG — credentials

## 0.2.0
- R18: `apply_credential(request_kwargs, cred, client)` nakłada poświadczenie na żądanie httpx (api_key w nagłówku
  albo query, bearer, basic, OAuth2 client credentials i JWT z cache tokenu `TokenCache`). Błąd: `CredentialApplyError` (502).
- Ruch wychodzący przez `app.core.outbound` (ochrona SSRF, D34).

## 0.1.0
- Sejf poświadczeń skopiowany z abpm: AES-256-GCM (`app.core.crypto`), rodzaje `api_key`, `bearer`, `basic`,
  `oauth2_client_credentials`, `oauth2_jwt`, API tylko z metadanymi, `resolve()` jako jedyny odczyt sekretu.
- Port `UsageCheck` (`set_usage_checks`), usunięcie używanego poświadczenia = 409 `credentials.in_use`.
