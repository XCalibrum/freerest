"""Encje logu wywołań mocków (CallLog) i wejść na system (AccessLog)."""

from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from modules.identity import Owned


class CallLog(Owned):
    __tablename__ = "call_logs"

    service_id: Mapped[str] = mapped_column(index=True)
    endpoint_id: Mapped[str] = mapped_column(default="")
    method: Mapped[str] = mapped_column(default="")
    path: Mapped[str] = mapped_column(default="")
    status: Mapped[int] = mapped_column(default=200)
    latency_ms: Mapped[int] = mapped_column(default=0)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "method": self.method,
            "path": self.path,
            "status": self.status,
            "response": self.response_json,
            "created_at": self.created_at.isoformat(),
        }


class AccessLog(Owned):
    """Kto i kiedy wchodził na system (W1): adres klienta, kanał, żądanie, status."""

    __tablename__ = "access_logs"

    system: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(default="rest")  # rest|soap
    client: Mapped[str] = mapped_column(default="")
    target: Mapped[str] = mapped_column(default="")
    status: Mapped[int] = mapped_column(default=0)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "client": self.client,
            "target": self.target,
            "status": self.status,
            "at": self.created_at.isoformat(),
        }
