"""Łączniki w paczce (klucz `connectors`): eksport bez sekretów, import z dopasowaniem poświadczeń po nazwie.

Poświadczenie w paczce to tylko `{"name", "kind"}`. Gdy po imporcie nie ma poświadczenia o tej nazwie,
łącznik powstaje wyłączony, z ostrzeżeniem „Uzupełnij poświadczenie”."""

from typing import Any

from app.core.errors import DomainError
from modules.connectors.models import ConnectorDef
from modules.connectors.service import create, get, list_all, remove
from modules.connectors.targets import upgrade_target
from modules.credentials import Credential, find_by_name

FIELDS = (
    "slug",
    "name",
    "description",
    "folder",
    "enabled",
    "mcp_enabled",
    "mcp_excluded",
    "exposed",
    "routes",
    "timeout_ms",
    "safer",
)


async def export_connector(session: Any, conn: ConnectorDef) -> dict[str, Any]:
    out = {key: getattr(conn, key) for key in FIELDS}
    target = upgrade_target(conn.target)
    for system in target["systems"]:
        cred_id = system.pop("credential_id", "")
        cred = await session.get(Credential, cred_id) if cred_id else None
        if cred is not None:
            system["credential"] = {"name": cred.name, "kind": cred.kind}
    out["target"] = target
    return out


async def export_connectors(session: Any, refs: list[str] | None = None) -> list[dict[str, Any]]:
    conns = [await get(session, r) for r in refs] if refs else await list_all(session)
    return [await export_connector(session, c) for c in conns]


async def apply_connectors(session: Any, owner_id: str, items: list[dict[str, Any]]) -> list[str]:
    """Tworzy (albo podmienia po kluczu) łączniki z paczki. Zwraca ostrzeżenia dla człowieka."""
    warnings: list[str] = []
    for raw in items:
        body = {k: raw[k] for k in FIELDS if k in raw}
        source = dict(raw.get("target") or {})
        legacy = source.pop("credential", None)
        source.pop("credential_id", None)
        target = upgrade_target(source)
        if isinstance(legacy, dict) and target["systems"]:
            target["systems"][0]["credential"] = legacy
        for system in target["systems"]:
            system["credential_id"] = ""
            wanted = system.pop("credential", None)
            if not (isinstance(wanted, dict) and wanted.get("name")):
                continue
            cred = await find_by_name(session, str(wanted["name"]))
            if cred is not None:
                system["credential_id"] = cred.id
            else:
                body["enabled"] = False
                warnings.append(
                    f"Uzupełnij poświadczenie „{wanted['name']}” ({wanted.get('kind', '?')}) "
                    f"i włącz łącznik „{raw.get('slug') or raw.get('name')}”."
                )
        body["target"] = target
        slug = str(raw.get("slug") or "")
        if slug:
            try:
                await remove(session, slug)
            except DomainError as exc:
                if exc.code != "connectors.not_found":
                    raise
        await create(session, body, owner_id)
    return warnings


class Packager:
    """Realizacja portu `packages.ConnectorPackager` (podpinana w `app/wiring.py`)."""

    async def apply(self, session: Any, owner_id: str, items: list[dict[str, Any]]) -> list[str]:
        return await apply_connectors(session, owner_id, items)

    async def export(self, session: Any, refs: list[str] | None = None) -> list[dict[str, Any]]:
        return await export_connectors(session, refs)
