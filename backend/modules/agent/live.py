"""Stan odpowiedzi w toku (w pamięci): bloki, słuchacze podglądu i rezerwacja miejsca."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import DomainError

MAX_PARALLEL = 3


@dataclass
class Run:
    conversation_id: str
    message_id: str = ""
    blocks: list[dict[str, Any]] = field(default_factory=list)
    partial: str = ""
    thinking: bool = False
    cancel: asyncio.Event = field(default_factory=asyncio.Event)
    listeners: set[asyncio.Queue[tuple[str, dict[str, Any]]]] = field(default_factory=set)
    result: dict[str, Any] | None = None
    task: asyncio.Task[None] | None = None

    def publish(self, kind: str, data: dict[str, Any]) -> None:
        for queue in self.listeners:
            queue.put_nowait((kind, data))

    def snapshot(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "blocks": self.blocks,
            "partial": self.partial,
            "thinking": self.thinking,
        }

    def put(self, index: int) -> None:
        self.publish("block", {"index": index, "block": self.blocks[index]})


ACTIVE: dict[str, Run] = {}


def current(conversation_id: str) -> Run | None:
    return ACTIVE.get(conversation_id)


def reserve(conversation_id: str) -> Run:
    """Zajmuje miejsce na odpowiedź, zanim wiadomość trafi do bazy. Potem `launch` albo `release`."""
    if conversation_id in ACTIVE:
        raise DomainError("agent.busy", "Agent jeszcze odpowiada w tej rozmowie.", 409)
    if len(ACTIVE) >= MAX_PARALLEL:
        raise DomainError(
            "agent.busy",
            f"Agent prowadzi już {MAX_PARALLEL} odpowiedzi naraz. Poczekaj na koniec jednej z nich.",
            409,
        )
    run = Run(conversation_id)
    ACTIVE[conversation_id] = run
    return run


def release(run: Run) -> None:
    ACTIVE.pop(run.conversation_id, None)
