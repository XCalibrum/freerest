"""API dla UI: adres i narzędzia serwera MCP systemu albo łącznika."""

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.core.db import get_session
from modules.identity import current_user
from modules.mcp_server.catalog import address, resolve
from modules.systems import public_base

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


@router.get("/{kind}/{slug}")
async def describe_server(
    request: Request,
    kind: str,
    slug: str,
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    """Usługi i narzędzia także wyłączone: widać, co można wystawić."""
    target = await resolve(session, kind, slug)
    return {
        "enabled": target.enabled,
        "url": public_base(str(request.base_url).rstrip("/")) + address(kind, slug),
        "groups": target.groups(),
        "headers": target.headers(),
    }
