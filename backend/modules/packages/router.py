"""API paczek: galeria seedów, instalacja, import i eksport."""

from typing import Any

from fastapi import APIRouter, Depends

from app.core.db import get_session
from modules.identity import current_user
from modules.packages import ports
from modules.packages import service as svc

router = APIRouter(prefix="/api/packages", tags=["packages"])


@router.get("")
async def list_packages(session=Depends(get_session), user=Depends(current_user)):
    return await svc.list_seeds(session)


@router.get("/{slug}/export")
async def export_package(slug: str, session=Depends(get_session), user=Depends(current_user)):
    return await svc.export_package(session, slug)


@router.get("/{slug}")
async def get_package(
    slug: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await svc.get_package(session, slug)


@router.get("/connectors/{ref}/export")
async def export_connector(ref: str, session=Depends(get_session), user=Depends(current_user)):
    """Pojedynczy łącznik jako paczka (bez sekretów: poświadczenie tylko z nazwy i rodzaju)."""
    return {"connectors": await ports.connector_packager.export(session, [ref])}


@router.post("/{slug}/install")
async def install_package(slug: str, session=Depends(get_session), user=Depends(current_user)):
    return await svc.apply_package(session, user.id, svc.read_seed(slug))


@router.post("/import")
async def import_package(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return await svc.apply_package(session, user.id, body)
