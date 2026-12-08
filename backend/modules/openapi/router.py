"""API importu OpenAPI: podgląd definicji i zastosowanie jej jako paczki."""

from typing import Any

from fastapi import APIRouter, Depends

from app.core.db import get_session
from modules.identity import current_user
from modules.openapi import service as svc

router = APIRouter(prefix="/api/openapi", tags=["openapi"])


@router.post("/preview")
async def preview(body: dict[str, Any], user=Depends(current_user)) -> dict[str, Any]:
    return svc.preview(str(body.get("definition", "")), str(body.get("system", "")))


@router.post("/import")
async def import_definition(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await svc.import_definition(session, user.id, body)
