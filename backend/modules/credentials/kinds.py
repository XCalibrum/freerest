"""Rodzaje poświadczeń (D33) i walidacja pól per rodzaj."""

import re
from typing import Any

from app.core.errors import ValidationFailed

MAX_SECRET = 8192
MAX_META = 16384

# rodzaj → (wymagane pola sekretu, opcjonalne pola sekretu, wymagane meta, opcjonalne meta)
KINDS: dict[str, tuple[set[str], set[str], set[str], set[str]]] = {
    "api_key": ({"value"}, set(), set(), {"location", "name"}),
    "bearer": ({"token"}, set(), set(), set()),
    "basic": ({"username", "password"}, set(), set(), set()),
    "oauth2_client_credentials": (
        {"client_id", "client_secret"},
        set(),
        {"token_url"},
        {"scope", "audience"},
    ),
    "oauth2_jwt": (
        {"client_id", "private_key"},
        set(),
        {"token_url"},
        {"grant", "algorithm", "key_id", "scope", "audience", "subject"},
    ),
}
JWT_GRANTS = ("client_assertion", "jwt_bearer")
JWT_ALGORITHMS = ("RS256", "PS256", "ES256")


def kinds_catalog() -> list[dict[str, Any]]:
    """Opis rodzajów dla UI (formularz per rodzaj)."""
    return [
        {
            "kind": k,
            "secret_fields": sorted(v[0] | v[1]),
            "meta_required": sorted(v[2]),
            "meta_optional": sorted(v[3]),
        }
        for k, v in KINDS.items()
    ]


def _private_key_ok(pem: str) -> bool:
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    try:
        load_pem_private_key(pem.strip().encode(), password=None)
    except (ValueError, TypeError):
        return False
    return True


def validate(kind: str, secret: dict[str, Any], meta: dict[str, Any]) -> dict[str, str]:
    """Sprawdza pola rodzaju, zwraca oczyszczone meta. Błędy jako ``ValidationFailed``."""
    if kind not in KINDS:
        raise ValidationFailed([f"kind: nieznany rodzaj poświadczenia „{kind}”"])
    req_secret, opt_secret, req_meta, opt_meta = KINDS[kind]
    issues: list[str] = []
    for name in sorted(req_secret):
        value = secret.get(name)
        if not isinstance(value, str) or not value.strip():
            issues.append(f"secret.{name}: uzupełnij pole")
        elif len(value) > MAX_SECRET:
            issues.append(f"secret.{name}: wartość jest zbyt długa")
    for extra in sorted(set(secret) - req_secret - opt_secret):
        issues.append(f"secret.{extra}: nieznane pole")
    meta = {k: v for k, v in meta.items() if v is not None and str(v) != ""}
    for name in sorted(req_meta):
        if not isinstance(meta.get(name), str) or not meta[name].strip():
            issues.append(f"meta.{name}: uzupełnij pole")
    for extra in sorted(set(meta) - req_meta - opt_meta):
        issues.append(f"meta.{extra}: nieznane pole")
    if kind == "api_key":
        location = meta.get("location") or "header"
        if location not in ("header", "query"):
            issues.append("meta.location: miejsce klucza to header albo query")
        name = meta.get("name") or "X-API-Key"
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(name)):
            issues.append("meta.name: niepoprawna nazwa nagłówka albo parametru")
        meta = {"location": location, "name": name}
    if kind == "oauth2_jwt":
        meta = {**meta, "grant": meta.get("grant") or JWT_GRANTS[0]}
        meta["algorithm"] = meta.get("algorithm") or JWT_ALGORITHMS[0]
        if meta["grant"] not in JWT_GRANTS:
            issues.append("meta.grant: nieznany sposób wymiany")
        if meta["algorithm"] not in JWT_ALGORITHMS:
            issues.append("meta.algorithm: nieznany algorytm")
        if secret.get("private_key") and not _private_key_ok(str(secret["private_key"])):
            issues.append("secret.private_key: klucz prywatny nie jest poprawnym PEM (bez hasła)")
    for name, value in meta.items():
        if len(str(value)) > MAX_META:
            issues.append(f"meta.{name}: wartość jest zbyt długa")
    if issues:
        raise ValidationFailed(issues, "Popraw dane poświadczenia.")
    return {k: str(v) for k, v in meta.items()}
