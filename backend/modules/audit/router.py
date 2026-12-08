"""API audytu."""

from typing import Any

from fastapi import APIRouter, Depends

from app.core.db import get_session
from modules.audit.service import recent
from modules.identity import current_user

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def list_audit(
    limit: int = 100,
    session=Depends(get_session),
    user=Depends(current_user),
) -> list[dict[str, Any]]:
    entries = await recent(session, limit)
    return [
        {
            "id": e.id,
            "action": e.action,
            "details": e.details,
            "created_at": e.created_at.isoformat(),
        }
        for e in entries
    ]
