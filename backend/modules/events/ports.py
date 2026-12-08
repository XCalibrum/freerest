"""Port publikacji eventów i realizacja pamięciowa (bez brokera)."""

from typing import Any, Protocol


class EventPublisher(Protocol):
    async def send(
        self,
        topic: str,
        payload: Any,
        *,
        key: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None: ...

    async def declare(self, topic: str, config: dict[str, Any]) -> None:
        """Utworzenie/aktualizacja tematu na brokerze (partycje, retencja, cleanup.policy…)."""
        ...


class MemoryEventPublisher:
    """Zapis w EventLog załatwia resztę; tu brak zewnętrznego brokera."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, Any, str | None, dict[str, str]]] = []
        self.declared: dict[str, dict[str, Any]] = {}

    async def send(
        self,
        topic: str,
        payload: Any,
        *,
        key: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.sent.append((topic, payload, key, dict(headers or {})))

    async def declare(self, topic: str, config: dict[str, Any]) -> None:
        self.declared[topic] = dict(config)
