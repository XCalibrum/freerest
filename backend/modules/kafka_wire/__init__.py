"""kafka_wire: freerest jako broker Kafki — natywny protokół na stanie symulacji `events`."""

import asyncio
import logging
import time

from modules.events import add_live_groups, on_group_reset
from modules.kafka_wire.server import KafkaWireServer

__all__ = ["KafkaWireServer", "start_kafka", "stop_kafka", "wire_status"]


async def start_kafka(
    bind_host: str, port: int, advertised_host: str, retry_for: float = 0.0
) -> KafkaWireServer | None:
    """Start brokera (port 0 = dowolny wolny); zajęty port nie zatrzymuje API — powód trafia do UI.
    `retry_for` > 0 ponawia bind przez tyle sekund (po `--reload` stary proces chwilę trzyma port)."""
    server = KafkaWireServer(bind_host, port, advertised_host)
    deadline = time.monotonic() + retry_for
    while True:
        try:
            await server.start()
            break
        except OSError as exc:
            KafkaWireServer.start_error = (
                f"port {port} zajęty albo niedostępny: {exc.strerror or exc}"
            )
            if time.monotonic() >= deadline:
                logging.getLogger("freerest.kafka").warning(
                    "Serwer tematów nie wystartował: %s", KafkaWireServer.start_error
                )
                return None
            await asyncio.sleep(0.5)
    KafkaWireServer.running, KafkaWireServer.start_error = server, ""
    unsubs = [
        on_group_reset(server.coordinator.force_rebalance),
        add_live_groups(server.coordinator.topic_view),
    ]
    server.unsubscribe = lambda: [u() for u in unsubs]
    return server


async def stop_kafka() -> None:
    if KafkaWireServer.running:
        KafkaWireServer.running.unsubscribe()
        await KafkaWireServer.running.stop()
        KafkaWireServer.running = None


def wire_status() -> dict[str, str]:
    """`bootstrap` działającego brokera albo `error` startu (oba puste = wyłączony)."""
    srv = KafkaWireServer.running
    return {"bootstrap": srv.bootstrap if srv else "", "error": KafkaWireServer.start_error}
