"""Encja dziennika audytu."""

from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from modules.identity import Owned


class AuditLog(Owned):
    __tablename__ = "audit_logs"

    action: Mapped[str] = mapped_column(index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
