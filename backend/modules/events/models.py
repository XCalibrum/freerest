"""Encje: temat (z konfiguracją jak w Kafce), wpis logu i offsety grup konsumentów."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from modules.identity import Owned


class TopicDef(Owned):
    """Temat zdarzeń wraz z systemem, który go udostępnia (slug SystemDef, pusty = bez systemu).

    `config_json` trzyma parametry tematu jak w Kafce (partycje, retencja, cleanup.policy, …),
    `dead_letter_of` wskazuje temat źródłowy dla `{temat}.DLT` i `{temat}.retry-{n}`.
    """

    __tablename__ = "topic_defs"

    slug: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str] = mapped_column(default="")
    system: Mapped[str] = mapped_column(default="", index=True)
    managed_object: Mapped[str] = mapped_column(default="", index=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dead_letter_of: Mapped[str] = mapped_column(default="", index=True)
    # następny offset na partycji („log end offset”) — offsety nie wracają po usunięciu rekordów
    offsets_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)

    @property
    def config(self) -> dict[str, Any]:
        from modules.events.config import with_defaults

        return with_defaults(self.config_json or {})

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "name": self.name or self.slug,
            "system": self.system,
            "channel": "kafka",
            "managed_object": self.managed_object,
            "readonly": bool(self.managed_object or self.dead_letter_of),
            "config": self.config,
            "dead_letter_of": self.dead_letter_of,
        }


class EventLog(Owned):
    """Rekord tematu: klucz, nagłówki, payload, partycja i offset (jak w logu Kafki).

    `status`: `ok` (widoczny dla konsumentów), `held` (temat wstrzymany — czeka na wznowienie).
    """

    __tablename__ = "event_logs"

    topic_slug: Mapped[str] = mapped_column(index=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(default=utcnow)
    source: Mapped[str] = mapped_column(default="")
    key: Mapped[str | None] = mapped_column(default=None, nullable=True)
    headers_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    partition: Mapped[int] = mapped_column(default=0)
    offset: Mapped[int] = mapped_column(default=0)
    size: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="ok", index=True)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "topic": self.topic_slug,
            "payload": self.payload_json,
            "occurred_at": self.occurred_at.isoformat(),
            "source": self.source,
            "key": self.key,
            "headers": self.headers_json or {},
            "partition": self.partition,
            "offset": self.offset,
            "size": self.size,
            "status": self.status,
        }


class ConsumerOffset(Owned):
    """Zatwierdzony offset grupy konsumentów na partycji i ostatni klient tej grupy."""

    __tablename__ = "consumer_offsets"
    __table_args__ = (UniqueConstraint("topic_slug", "group_id", "partition"),)

    topic_slug: Mapped[str] = mapped_column(index=True)
    group_id: Mapped[str] = mapped_column(index=True)
    partition: Mapped[int] = mapped_column(default=0)
    committed: Mapped[int] = mapped_column(default=0)
    client: Mapped[str] = mapped_column(default="")
    last_seen: Mapped[datetime] = mapped_column(default=utcnow)
