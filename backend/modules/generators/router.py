"""API generatora: start, podgląd postępu, stop."""

from typing import Any

from fastapi import APIRouter, Depends

from app.core.db import get_session
from modules.generators import service as svc
from modules.identity import current_user

router = APIRouter(prefix="/api/generators", tags=["generators"])


@router.get("")
async def list_runs(target: str = "", session=Depends(get_session), user=Depends(current_user)):
    return [r.public() for r in await svc.list_runs(session, target)]


@router.post("")
async def start_run(
    body: dict[str, Any],
    wait: bool = False,
    session=Depends(get_session),
    user=Depends(current_user),
):
    """Startuje przebieg; `?wait=true` czeka na koniec (krótkie serie, skrypty CI)."""
    run = await svc.start_run(session, user.id, body)
    if wait:
        await svc.wait_run(run.id, timeout=60)
    return (await svc.get_run(session, run.id)).public()


@router.get("/{run_id}")
async def get_run(run_id: str, session=Depends(get_session), user=Depends(current_user)):
    return (await svc.get_run(session, run_id)).public()


@router.post("/{run_id}/stop")
async def stop_run(run_id: str, session=Depends(get_session), user=Depends(current_user)):
    return (await svc.stop_run(session, run_id)).public()
