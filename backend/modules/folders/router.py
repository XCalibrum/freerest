"""API folderów: grupy zasobów danego rodzaju (system/object/topic/queue)."""

from typing import Any

from fastapi import APIRouter, Depends

from app.core.db import get_session
from modules.folders import service as svc
from modules.identity import current_user

router = APIRouter(prefix="/api/folders", tags=["folders"])


@router.get("")
async def list_folders(kind: str, session=Depends(get_session), user=Depends(current_user)):
    return [f.public() for f in await svc.list_folders(session, kind)]


@router.post("")
async def create_folder(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return (await svc.create_folder(session, user.id, body)).public()


@router.put("/{folder_id}")
async def update_folder(
    folder_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return (await svc.update_folder(session, folder_id, body)).public()


@router.delete("/{folder_id}")
async def delete_folder(
    folder_id: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, bool]:
    await svc.delete_folder(session, folder_id)
    return {"ok": True}
