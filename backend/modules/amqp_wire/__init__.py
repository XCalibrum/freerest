"""amqp_wire: freerest jako broker RabbitMQ — natywny AMQP 0-9-1 na stanie symulacji `queues`."""

import asyncio
import logging
import time

from modules.amqp_wire.server import AmqpWireServer

__all__ = ["AmqpWireServer", "amqp_status", "start_amqp", "stop_amqp"]


async def start_amqp(
    bind_host: str,
    port: int,
    advertised_host: str,
    user: str = "guest",
    password: str = "guest",  # noqa: S107
    retry_for: float = 0.0,
) -> AmqpWireServer | None:
    """Start brokera (port 0 = dowolny wolny); zajęty port nie zatrzymuje API. `retry_for` > 0 ponawia
    bind przez tyle sekund (po `--reload` stary proces chwilę trzyma port)."""
    server = AmqpWireServer(bind_host, port, advertised_host, user, password)
    deadline = time.monotonic() + retry_for
    while True:
        try:
            await server.start()
            break
        except OSError as exc:
            AmqpWireServer.start_error = (
                f"port {port} zajęty albo niedostępny: {exc.strerror or exc}"
            )
            if time.monotonic() >= deadline:
                logging.getLogger("freerest.amqp").warning(
                    "AMQP nie wystartował: %s", AmqpWireServer.start_error
                )
                return None
            await asyncio.sleep(0.5)
    AmqpWireServer.running, AmqpWireServer.start_error = server, ""
    return server


async def stop_amqp() -> None:
    if AmqpWireServer.running:
        await AmqpWireServer.running.stop()
        AmqpWireServer.running = None


def amqp_status() -> dict[str, str]:
    """`url` działającego brokera (z hasłem zamaskowanym przez wołającego) albo `error` startu."""
    srv = AmqpWireServer.running
    return {"url": srv.url if srv else "", "error": AmqpWireServer.start_error}
