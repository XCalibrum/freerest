"""Port publikacji do RabbitMQ i realizacja pamięciowa (bez brokera)."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class QueueTarget:
    """Dokąd wysyłamy: kolejka (pusta = publikacja na exchange), wiązka i klucz routingu."""

    name: str
    exchange: str = ""
    routing_key: str = ""
    durable: bool = True

    @property
    def key(self) -> str:
        return self.routing_key or self.name


class QueuePublisher(Protocol):
    async def send(
        self, target: QueueTarget, payload: Any, properties: dict[str, Any] | None = None
    ) -> None: ...

    async def declare_queue(self, queue: dict[str, Any]) -> None: ...

    async def declare_exchange(self, exchange: dict[str, Any]) -> None: ...

    async def declare_binding(self, binding: dict[str, Any]) -> None: ...


class MemoryQueuePublisher:
    """Zapis w `QueueMessage` załatwia resztę. Tu brak zewnętrznego brokera."""

    def __init__(self) -> None:
        self.sent: list[tuple[QueueTarget, Any, dict[str, Any]]] = []
        self.declared: list[tuple[str, dict[str, Any]]] = []

    async def send(
        self, target: QueueTarget, payload: Any, properties: dict[str, Any] | None = None
    ) -> None:
        self.sent.append((target, payload, dict(properties or {})))

    async def declare_queue(self, queue: dict[str, Any]) -> None:
        self.declared.append(("queue", queue))

    async def declare_exchange(self, exchange: dict[str, Any]) -> None:
        self.declared.append(("exchange", exchange))

    async def declare_binding(self, binding: dict[str, Any]) -> None:
        self.declared.append(("binding", binding))
