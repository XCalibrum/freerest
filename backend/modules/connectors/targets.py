"""Systemy docelowe łącznika: `target = {systems: [{id, name, base_url, credential_id}], services: [{system, ...}]}`.

System trzyma wspólny adres i poświadczenie swoich usług. Adres usługi REST/SOAP może być pusty (adres systemu),
względny (`/api/v2`, doklejany do adresu systemu) albo pełny (`http://...`, zastępuje adres systemu).
Starszy zapis `{credential_id, services}` czytany jest jako jeden system."""

from typing import Any

DEFAULT_ID = "default"
DEFAULT_NAME = "System docelowy"


def upgrade_target(target: dict[str, Any] | None) -> dict[str, Any]:
    """Cel w bieżącym kształcie. Każda usługa należy do któregoś z systemów."""
    target = dict(target or {})
    services = [dict(s) for s in target.get("services") or [] if isinstance(s, dict)]
    raw = target.get("systems")
    if isinstance(raw, list):
        systems = [dict(s) for s in raw if isinstance(s, dict)]
    else:
        systems = []
        cred = str(target.get("credential_id") or "")
        if services or cred:
            urls = {
                str(s.get("base_url") or "") for s in services if s.get("kind", "rest") == "rest"
            }
            base = urls.pop() if len(urls) == 1 else ""
            if base:
                for s in services:
                    if s.get("kind", "rest") == "rest":
                        s["base_url"] = ""
            systems = [
                {"id": DEFAULT_ID, "name": DEFAULT_NAME, "base_url": base, "credential_id": cred}
            ]
    if services and not systems:
        systems = [{"id": DEFAULT_ID, "name": DEFAULT_NAME, "base_url": "", "credential_id": ""}]
    ids = {s.get("id") for s in systems}
    for svc in services:
        if svc.get("system") not in ids:
            svc["system"] = systems[0].get("id")
    return {"systems": systems, "services": services}


def system_of(target: dict[str, Any] | None, svc: dict[str, Any]) -> dict[str, Any]:
    """System, do którego należy usługa docelowa."""
    systems = upgrade_target(target)["systems"]
    return next(
        (s for s in systems if s.get("id") == svc.get("system")), systems[0] if systems else {}
    )


def join_url(base: str, own: str) -> str:
    """Adres usługi: pełny wygrywa, względny i pusty opierają się na adresie systemu."""
    if "://" in own:
        return own.rstrip("/")
    base = base.rstrip("/")
    return f"{base}/{own.strip('/')}" if own.strip("/") else base
