"""API ustawień aplikacji: host publiczny (podmiała localhosta i nazwę komputera w adresach)."""

from typing import Any

from fastapi import APIRouter, Depends

from app.brokers import restart_brokers
from app.core.config import advertised_host
from app.core.db import get_session
from modules.amqp_wire import amqp_status
from modules.appsettings import service
from modules.identity import current_user
from modules.kafka_wire import wire_status

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _brokers_running() -> bool:
    """Czy wbudowane serwery kanałów działają (wtedy zmiana hosta wymaga ich restartu)."""
    return bool(wire_status()["bootstrap"] or amqp_status()["url"])


def _view(public_host: str) -> dict[str, Any]:
    """Ustawienie z bazy plus host, który faktycznie jedzie w adresach (po wszystkich fallbackach)."""
    return {"public_host": public_host, "effective_host": advertised_host()}


@router.get("")
async def read_settings(
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    return _view(await service.get_public_host(session))


@router.put("")
async def write_settings(
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    previous = await service.get_public_host(session)
    value = await service.save_public_host(session, body.get("public_host"))
    # Brokery ogłaszają host przy starcie: po zmianie restart, żeby nowe adresy były aktualne.
    if value != previous and _brokers_running():
        await restart_brokers()
    return _view(value)
