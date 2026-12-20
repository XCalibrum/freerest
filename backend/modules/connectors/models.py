"""Encje łączników: para systemów (wystawiasz B, system docelowy C), połączenia operacji i przebiegi."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from modules.identity import Owned


class ConnectorDef(Owned):
    """Łącznik: usługi wystawiane na B, usługi systemu docelowego C i połączenia operacja B → operacja C."""

    __tablename__ = "connectors"

    slug: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str] = mapped_column()
    description: Mapped[str] = mapped_column(default="")
    folder: Mapped[str] = mapped_column(default="")
    enabled: Mapped[bool] = mapped_column(default=True)
    # operacje B wystawione agentom AI jako serwer MCP (D41)
    mcp_enabled: Mapped[bool] = mapped_column(default=False)
    # usługi B wyłączone z MCP: "service:{id}"
    mcp_excluded: Mapped[list[str]] = mapped_column(JSON, default=list)
    # B: {services: [{id, slug, name, kind, ...konfiguracja usługi, operations: [...]}]}
    exposed: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # C: {credential_id, services: [...]}
    target: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # [{exposed_op, target_op, request_mapping, response_mapping, errors: [{source, target, mapping, retry}]}]
    routes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    timeout_ms: Mapped[int] = mapped_column(default=10_000)
    # „safer”: odkładanie komunikatów z tematu/kolejki, gdy system docelowy jest niedostępny
    # {enabled, retry_interval_s, max_attempts}
    safer: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(default=1)


class ConnectorRun(Owned):
    """Przebieg łącznika: operacja B, wynik, rodzaj wyniku C (D36) i kroki (z maskowaniem)."""

    __tablename__ = "connector_runs"

    connector_id: Mapped[str] = mapped_column(index=True)
    operation: Mapped[str] = mapped_column(default="", index=True)
    started_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    duration_ms: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="ok")  # ok | error
    outcome: Mapped[str] = mapped_column(default="ok")  # ok|http_error|soap_fault|timeout|...
    http_status: Mapped[int] = mapped_column(default=200)
    correlation_id: Mapped[str] = mapped_column(default="")
    source: Mapped[str] = mapped_column(default="")  # rest|soap|kafka|rabbit|test
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "connector_id": self.connector_id,
            "operation": self.operation,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "outcome": self.outcome,
            "http_status": self.http_status,
            "correlation_id": self.correlation_id,
            "source": self.source,
            "steps": self.steps,
        }


class SaferEntry(Owned):
    """Komunikat skonsumowany z tematu/kolejki, którego nie dało się przekazać (system docelowy niedostępny).
    `pending` czeka na kolejną próbę, `failed` wyczerpał próby i zostaje do ręcznej decyzji."""

    __tablename__ = "connector_safer"

    connector_id: Mapped[str] = mapped_column(index=True)
    operation: Mapped[str] = mapped_column(default="")
    source: Mapped[str] = mapped_column(default="")  # kafka | rabbit
    channel: Mapped[str] = mapped_column(default="")  # temat albo kolejka wejściowa
    correlation_id: Mapped[str] = mapped_column(default="")
    message: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(default="pending", index=True)  # pending | failed
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str] = mapped_column(default="")
    last_attempt_at: Mapped[datetime | None] = mapped_column(default=None)
    next_attempt_at: Mapped[datetime] = mapped_column(default=utcnow)

    def public(self) -> dict[str, Any]:
        def iso(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        return {
            "id": self.id,
            "connector_id": self.connector_id,
            "operation": self.operation,
            "source": self.source,
            "channel": self.channel,
            "correlation_id": self.correlation_id,
            "message": self.message,
            "state": self.state,
            "attempts": self.attempts,
            "last_error": self.last_error,
            "created_at": iso(self.created_at),
            "last_attempt_at": iso(self.last_attempt_at),
            "next_attempt_at": iso(self.next_attempt_at) if self.state == "pending" else None,
        }
