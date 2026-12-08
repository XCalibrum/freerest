"""Encja przebiegu generatora eventów/komunikatów."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from modules.identity import Owned

SCENARIOS = ("single", "series", "stream", "burst")
TARGETS = ("topic", "queue")
SOURCES = ("template", "records")


class GeneratorRun(Owned):
    """Jeden przebieg generatora: cel, scenariusz, źródło danych i postęp."""

    __tablename__ = "generator_runs"

    target_kind: Mapped[str] = mapped_column(default="topic")
    target: Mapped[str] = mapped_column(index=True)
    scenario: Mapped[str] = mapped_column(default="single")
    count: Mapped[int] = mapped_column(default=1)
    interval_ms: Mapped[int] = mapped_column(default=0)
    burst_size: Mapped[int] = mapped_column(default=1)
    source: Mapped[str] = mapped_column(default="template")
    object_key: Mapped[str] = mapped_column(default="")
    template_json: Mapped[Any] = mapped_column(JSON, default=dict)
    options_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="running")
    sent: Mapped[int] = mapped_column(default=0)
    error: Mapped[str] = mapped_column(default="")
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(default=None, nullable=True)

    def public(self) -> dict[str, Any]:
        total = self.count if self.count > 0 else None
        return {
            "id": self.id,
            "target_kind": self.target_kind,
            "target": self.target,
            "scenario": self.scenario,
            "count": self.count,
            "interval_ms": self.interval_ms,
            "burst_size": self.burst_size,
            "source": self.source,
            "object": self.object_key,
            "template": self.template_json,
            "options": self.options_json,
            "status": self.status,
            "sent": self.sent,
            "total": total,
            "progress": round(self.sent / total, 3) if total else None,
            "error": self.error,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }
