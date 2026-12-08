"""Zdarzenia wbudowanych brokerów (Kafka, RabbitMQ) jako zwykłe logi `logging`.

Każdy wpis niesie w `extra["live"]` klienta, kanał i szczegóły — strumień na żywo (R21) podpina
pod te loggery własny handler. Poziomy: DEBUG = rutyna protokołu (Fetch, Heartbeat, ack),
INFO = zdarzenie warte uwagi (połączenie, deklaracja, consume, grupa), WARNING/ERROR = problem.
"""

import logging
from typing import Any

KAFKA = logging.getLogger("freerest.kafka")
RABBIT = logging.getLogger("freerest.amqp")
#: logger → broker w strumieniu na żywo
BROKER_LOGGERS = {"freerest.kafka": "kafka", "freerest.amqp": "rabbit", "freerest.queues": "rabbit"}


def note(
    logger: logging.Logger,
    level: int,
    message: str,
    *,
    client: str = "",
    channel: str = "",
    **details: Any,
) -> None:
    if logger.isEnabledFor(level):
        live = {"client": client, "channel": channel, "details": details}
        logger.log(level, "%s", message, extra={"live": live})
