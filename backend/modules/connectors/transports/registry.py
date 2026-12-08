"""Rejestr transportów do C per rodzaj celu."""

from modules.connectors.transports import TargetTransport
from modules.connectors.transports.kafka import KafkaTransport, close_producers
from modules.connectors.transports.rabbit import RabbitTransport, close_connections
from modules.connectors.transports.rest import RestTransport
from modules.connectors.transports.soap import SoapTransport

TRANSPORTS: dict[str, TargetTransport] = {
    "rest": RestTransport(),
    "soap": SoapTransport(),
    "kafka": KafkaTransport(),
    "rabbit": RabbitTransport(),
}


async def close_clients() -> None:
    """Zamyka producentów Kafki i połączenia AMQP do zewnętrznych brokerów (lifespan)."""
    await close_producers()
    await close_connections()
