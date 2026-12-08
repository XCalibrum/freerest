"""Serwer AMQP 0-9-1 freerest: przyjmuje połączenia klientów RabbitMQ (vhost `/`, login PLAIN)."""

import asyncio
import contextlib
import logging
from typing import Any

from modules.amqp_wire.connection import AmqpConnection

log = logging.getLogger("freerest.amqp")


class AmqpWireServer:
    """Broker AMQP freerest; `running` / `start_error` mówią UI, czy i gdzie działa."""

    running: "AmqpWireServer | None" = None
    start_error: str = ""

    def __init__(
        self, bind_host: str, port: int, advertised_host: str, user: str, password: str
    ) -> None:
        self.bind_host, self.port, self.advertised_host = bind_host, port, advertised_host
        self.user, self.password = user, password
        self.connections: set[AmqpConnection] = set()
        self.consumer_count: dict[str, int] = {}
        self.auto_delete: set[str] = set()
        self._server: asyncio.base_events.Server | None = None
        self._signal: asyncio.Event | None = None

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, self.bind_host, self.port)
        self.port = self._server.sockets[0].getsockname()[1]
        log.info("AMQP (freerest) słucha na %s:%s", self.bind_host, self.port)

    async def stop(self) -> None:
        for conn in list(self.connections):
            conn.writer.close()
        if self._server:
            self._server.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), 2)

    @property
    def url(self) -> str:
        return f"amqp://{self.user}:{self.password}@{self.advertised_host}:{self.port}/"

    def _event(self) -> asyncio.Event:
        if self._signal is None:
            self._signal = asyncio.Event()
        return self._signal

    def wake(self) -> None:
        """Nowy komunikat albo zwolnione miejsce (ack) — konsumenci sprawdzają kolejki od razu."""
        self._event().set()

    async def wait_for_data(self, timeout: float) -> None:
        signal = self._event()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(signal.wait(), timeout)  # publikacje z HTTP/UI łapie odpytywanie
        signal.clear()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        conn = AmqpConnection(self, reader, writer)
        self.connections.add(conn)
        await conn.run()

    def status(self) -> dict[str, Any]:
        return {"url": self.url}
