"""Encje Rabbit: kolejka (z argumentami jak w RabbitMQ), exchange, binding, komunikat i konsument."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from modules.identity import Owned


class QueueDef(Owned):
    """Kolejka komunikatów Rabbit wraz z systemem, który ją udostępnia.

    `arguments_json` to argumenty deklaracji (`x-message-ttl`, `x-max-length`, `x-overflow`,
    `x-max-priority`, `x-delivery-limit`, `x-dead-letter-exchange`, `x-dead-letter-routing-key`),
    `config_json` — ustawienia symulacji (stan W5, odrzucanie przez konsumenta)."""

    __tablename__ = "queue_defs"

    slug: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str] = mapped_column(default="")
    description: Mapped[str] = mapped_column(default="")
    # exchange pusty = domyślna wiązka Rabbit: wiadomość trafia wprost do kolejki o tej nazwie
    exchange: Mapped[str] = mapped_column(default="")
    routing_key: Mapped[str] = mapped_column(default="")
    durable: Mapped[bool] = mapped_column(default=True)
    system: Mapped[str] = mapped_column(default="", index=True)
    managed_object: Mapped[str] = mapped_column(default="", index=True)
    queue_type: Mapped[str] = mapped_column(default="classic")
    exclusive: Mapped[bool] = mapped_column(default=False)
    auto_delete: Mapped[bool] = mapped_column(default=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dead_letter_of: Mapped[str] = mapped_column(default="")

    @property
    def arguments(self) -> dict[str, Any]:
        return dict(self.arguments_json or {})

    @property
    def config(self) -> dict[str, Any]:
        raw = self.config_json or {}
        return {
            "state": raw.get("state", "ok"),
            "reject": {"percent": 0, "when": None, **(raw.get("reject") or {})},
        }

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "name": self.name or self.slug,
            "description": self.description,
            "system": self.system,
            "channel": "rabbit",
            "exchange": self.exchange,
            "routing_key": self.routing_key or self.slug,
            "durable": self.durable,
            "queue_type": self.queue_type or "classic",
            "exclusive": self.exclusive,
            "auto_delete": self.auto_delete,
            "arguments": self.arguments,
            "config": self.config,
            "dead_letter_of": self.dead_letter_of,
            "managed_object": self.managed_object,
            "readonly": bool(self.managed_object),
        }


class ExchangeDef(Owned):
    """Exchange: typ direct/topic/fanout/headers, trwałość, auto-delete."""

    __tablename__ = "exchange_defs"

    name: Mapped[str] = mapped_column(unique=True, index=True)
    type: Mapped[str] = mapped_column(default="direct")
    durable: Mapped[bool] = mapped_column(default=True)
    auto_delete: Mapped[bool] = mapped_column(default=False)
    system: Mapped[str] = mapped_column(default="", index=True)
    managed_object: Mapped[str] = mapped_column(default="")

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "durable": self.durable,
            "auto_delete": self.auto_delete,
            "system": self.system,
            "managed_object": self.managed_object,
        }


class BindingDef(Owned):
    """Binding exchange → kolejka z kluczem routingu albo argumentami nagłówków (`x-match`)."""

    __tablename__ = "binding_defs"
    __table_args__ = (UniqueConstraint("exchange", "queue", "routing_key"),)

    exchange: Mapped[str] = mapped_column(index=True)
    queue: Mapped[str] = mapped_column(index=True)
    routing_key: Mapped[str] = mapped_column(default="")
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "exchange": self.exchange,
            "queue": self.queue,
            "routing_key": self.routing_key,
            "arguments": self.arguments_json or {},
        }


class QueueMessage(Owned):
    """Komunikat w kolejce: właściwości AMQP, stan dostarczenia i historia `x-death`.

    `state`: ready → unacked → acked; `dead` (przekazany do DLX albo porzucony), `held`
    (kolejka wstrzymana), `purged`."""

    __tablename__ = "queue_messages"

    queue_slug: Mapped[str] = mapped_column(index=True)
    payload_json: Mapped[Any] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(default="")
    delivered_at: Mapped[datetime] = mapped_column(default=utcnow)
    exchange: Mapped[str] = mapped_column(default="")
    routing_key: Mapped[str] = mapped_column(default="")
    properties_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(default="ready", index=True)
    priority: Mapped[int] = mapped_column(default=0)
    delivery_count: Mapped[int] = mapped_column(default=0)
    consumer: Mapped[str] = mapped_column(default="")
    expires_at: Mapped[datetime | None] = mapped_column(default=None, nullable=True)
    reason: Mapped[str] = mapped_column(default="")

    @property
    def headers(self) -> dict[str, Any]:
        return dict((self.properties_json or {}).get("headers") or {})

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "queue": self.queue_slug,
            "payload": self.payload_json,
            "delivered_at": self.delivered_at.isoformat(),
            "source": self.source,
            "exchange": self.exchange,
            "routing_key": self.routing_key,
            "properties": self.properties_json or {},
            "headers": self.headers,
            "state": self.state,
            "priority": self.priority,
            "delivery_count": self.delivery_count,
            "redelivered": self.delivery_count > 1,
            "consumer": self.consumer,
            "reason": self.reason,
        }


class QueueConsumer(Owned):
    """Konsument podłączony przez API: tag, adres klienta, prefetch i ostatnia aktywność."""

    __tablename__ = "queue_consumers"
    __table_args__ = (UniqueConstraint("queue_slug", "tag"),)

    queue_slug: Mapped[str] = mapped_column(index=True)
    tag: Mapped[str] = mapped_column(default="")
    client: Mapped[str] = mapped_column(default="")
    prefetch: Mapped[int] = mapped_column(default=0)
    delivered: Mapped[int] = mapped_column(default=0)
    last_seen: Mapped[datetime] = mapped_column(default=utcnow)
