"""Wywołanie C dla łącznika: poświadczenie właściwego systemu docelowego z sejfu i transport właściwego rodzaju."""

from typing import Any

from modules.connectors.models import ConnectorDef
from modules.connectors.transports import TargetResult, get_transport
from modules.credentials import ResolvedCredential, resolve


async def credential_for(
    session: Any, conn: ConnectorDef, system: dict[str, Any]
) -> ResolvedCredential | None:
    cred_id = system.get("credential_id")
    if not cred_id:
        return None
    return await resolve(session, str(cred_id), context=f"connector:{conn.slug}")


async def call_target(
    session: Any,
    conn: ConnectorDef,
    target: dict[str, Any],
    payload: Any,
    ctx: dict[str, Any] | None = None,
    cred: ResolvedCredential | None = None,
) -> TargetResult:
    """``target``: konfiguracja z ``spec.target_config`` (usługa + operacja C)."""
    transport = get_transport(str(target.get("kind", "rest")))
    return await transport.call(
        target, payload, cred, (conn.timeout_ms or 10_000) / 1000, ctx or {}
    )
