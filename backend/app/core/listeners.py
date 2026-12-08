"""Słuchacze publikacji brokerów (tematy, kolejki): wywołanie po zapisaniu komunikatu.

Słuchacz nie blokuje publikacji: domyślnie idzie w tle (`asyncio.create_task`, własna sesja z
`app.core.db.holder`). Testy włączają tryb `inline` (słuchacz wołany po kolei), bo wszystkie sesje
dzielą tam jedno połączenie SQLite w pamięci. Błąd słuchacza nigdy nie psuje publikacji.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger("freerest.listeners")

PublishListener = Callable[[str, dict[str, Any]], Awaitable[None]]


class PublishHub:
    inline: bool = False  # wspólne dla wszystkich hubów (tryb testów)

    def __init__(self, name: str) -> None:
        self.name = name
        self._listeners: list[PublishListener] = []
        self._tasks: set[asyncio.Task[None]] = set()

    def add(self, listener: PublishListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove(self, listener: PublishListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    async def _safe(self, listener: PublishListener, channel: str, message: dict[str, Any]) -> None:
        try:
            await listener(channel, message)
        except Exception:
            log.exception("Słuchacz publikacji %s na %s zawiódł", self.name, channel)

    async def notify(self, channel: str, message: dict[str, Any]) -> None:
        for listener in list(self._listeners):
            if PublishHub.inline:
                await self._safe(listener, channel, message)
            else:
                task = asyncio.create_task(self._safe(listener, channel, message))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)

    async def drain(self) -> None:
        """Czeka, aż skończą się słuchacze w tle (testy, zamykanie aplikacji)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)


def set_inline(inline: bool) -> None:
    PublishHub.inline = inline
