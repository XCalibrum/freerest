"""Usługa audytu: zapis zdarzeń i ich odczyt."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.audit.models import AuditLog
from modules.identity import ADMIN_ID


async def log_action(
    session: AsyncSession,
    action: str,
    details: dict[str, Any] | None = None,
    owner_id: str = ADMIN_ID,
) -> AuditLog:
    entry = AuditLog(action=action, details=details or {}, owner_id=owner_id)
    session.add(entry)
    await session.commit()
    return entry


async def recent(session: AsyncSession, limit: int = 100) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    )
    return list(result)
