"""Wbudowane brokery freerest (Kafka, AMQP): start w tle przy starcie aplikacji, zatrzymanie i restart z UI."""

import asyncio
import contextlib

from app.core.config import advertised_host, get_settings
from modules.amqp_wire import start_amqp, stop_amqp
from modules.kafka_wire import start_kafka, stop_kafka

# po `--reload` stary worker jeszcze chwilę trzyma porty — tyle sekund ponawiamy bind
RETRY_SECONDS = 15.0

_lock = asyncio.Lock()
_pending: asyncio.Task | None = None


async def start_brokers(retry_for: float = RETRY_SECONDS) -> None:
    """Startuje brokery z włączonym portem (0 = wyłączony); zajęty port daje `*_error` w statusie."""
    settings = get_settings()
    if settings.kafka_port > 0:
        await start_kafka(settings.bind_host, settings.kafka_port, advertised_host(), retry_for)
    if settings.amqp_port > 0:
        await start_amqp(
            settings.bind_host,
            settings.amqp_port,
            advertised_host(),
            settings.amqp_user,
            settings.amqp_password,
            retry_for,
        )


def start_brokers_in_background() -> None:
    """Start przy starcie aplikacji — ponawianie bindu nie opóźnia startu API."""
    global _pending
    _pending = asyncio.create_task(start_brokers())


async def stop_brokers() -> None:
    global _pending
    if _pending and not _pending.done():
        _pending.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _pending
    _pending = None
    await stop_kafka()
    await stop_amqp()


async def restart_brokers(retry_for: float = 5.0) -> None:
    """Zatrzymuje i ponownie uruchamia oba brokery (przycisk w Ustawieniach). Połączenia klientów zostają
    zerwane; stan tematów i kolejek jest w symulacji, więc zostaje."""
    async with _lock:
        await stop_brokers()
        await start_brokers(retry_for)
