"""Ustawienia aplikacji: odczyt i zmiana wartości (host publiczny), nadpisanie `app.core.config`."""

from typing import Any

from app.core import config
from app.core import db as dbmod
from app.core.errors import ValidationFailed
from modules.appsettings.models import AppSetting

PUBLIC_HOST = "public_host"


def _clean_host(raw: Any) -> str:
    """Normalizuje hosta publicznego: goła nazwa, bez schematu, ścieżki, portu, spacji i danych logowania."""
    host = str(raw or "").strip()
    if not host:
        return ""
    if any(ch in host for ch in "@:/ "):
        raise ValidationFailed(
            ["public_host: podaj samą nazwę hosta (domenę lub IP), bez schematu, ścieżki i portu"]
        )
    return host


async def get_public_host(session: Any) -> str:
    """Host publiczny zapisany w bazie (pusty, gdy ustawienie nie istnieje albo zostało wyczyszczone)."""
    row = await session.get(AppSetting, PUBLIC_HOST)
    return row.value if row else ""


async def save_public_host(session: Any, raw: Any) -> str:
    """Zapisuje hosta publicznego (także pusty: powrót do `FREEREST_PUBLIC_HOST` albo nazwy komputera)."""
    host = _clean_host(raw)
    row = await session.get(AppSetting, PUBLIC_HOST)
    if row is None:
        session.add(AppSetting(key=PUBLIC_HOST, value=host))
    else:
        row.value = host
    await session.commit()
    config.set_public_host(host)
    return host


async def load_stored() -> None:
    """Przy starcie: wartość z bazy trafia do nadpisania w `app.core.config`, zanim wystartują brokery."""
    async with dbmod.holder.sessionmaker() as session:
        config.set_public_host(await get_public_host(session))
