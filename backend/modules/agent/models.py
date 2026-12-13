"""Encje agenta: rozmowa i wiadomości."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from modules.identity import Owned


def _iso(value: datetime | None) -> str | None:
    """SQLite gubi strefę, a w bazie trzymamy UTC."""
    if value is None:
        return None
    return value.isoformat() if value.tzinfo else f"{value.isoformat()}+00:00"


class AgentConversation(Owned):
    """Rozmowa z agentem. `session_*` mówi, którą sesję silnika można kontynuować."""

    __tablename__ = "agent_conversations"

    title: Mapped[str] = mapped_column(default="")
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    session_id: Mapped[str] = mapped_column(default="")
    session_key: Mapped[str] = mapped_column(default="")  # co założyło sesję
    # wybór z ostatniej wiadomości, pusty = domyślny z Ustawień. Dotyczy tylko silnika `engine`.
    engine: Mapped[str] = mapped_column(default="")
    model: Mapped[str] = mapped_column(default="")
    effort: Mapped[str] = mapped_column(default="")
    # załączniki jeszcze niewysłane: [{name, size}]
    pending: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "engine": self.engine,
            "model": self.model,
            "effort": self.effort,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class AgentMessage(Owned):
    """Wiadomość użytkownika albo odpowiedź agenta.

    `blocks` odpowiedzi w kolejności: `{type: "text", text}` i `{type: "tool", id, name, input, ok, result}`."""

    __tablename__ = "agent_messages"

    conversation_id: Mapped[str] = mapped_column(index=True)
    role: Mapped[str] = mapped_column()  # user | assistant
    text: Mapped[str] = mapped_column(default="")
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(default="done")  # running | done | failed | cancelled
    error: Mapped[str] = mapped_column(default="")

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "text": self.text,
            "attachments": self.attachments or [],
            "blocks": self.blocks or [],
            "status": self.status,
            "error": self.error,
            "created_at": _iso(self.created_at),
        }
