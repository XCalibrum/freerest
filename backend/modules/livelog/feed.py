"""Strumień na żywo: publikacje na tematy i kolejki oraz zdarzenia brokerów, w pamięci, z subskrybentami (SSE).

Trzy bufory pierścieniowe, żeby rutyna protokołu nie wypychała ważnych wpisów:
`message` (publikacje, 500), `log` (zdarzenia brokera INFO+, 1000), `debug` (rutyna protokołu, 500).
To log diagnostyczny, nie magazyn: restart aplikacji go czyści, a trwałe logi mają tematy i kolejki.
Numer `seq` jest wspólny i rośnie monotonicznie, więc klient po zerwaniu połączenia dociąga to,
co przegapił (`Last-Event-ID`).
"""

import asyncio
import json
import logging
from collections import deque
from datetime import UTC, datetime
from typing import Any

from app.core.brokerlog import BROKER_LOGGERS

MAX_ENTRIES = 500
SIZES = {"message": MAX_ENTRIES, "log": 1000, "debug": 500}
_QUEUE_LIMIT = 2000  # wolny subskrybent nie blokuje brokera — nadmiar gubi


def _plain(value: Any) -> Any:
    """Szczegóły do JSON-a (bajty, tabele AMQP, daty → tekst)."""
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


class LiveFeed:
    def __init__(self, size: int = MAX_ENTRIES) -> None:
        sizes = {**SIZES, "message": size}
        self._buckets: dict[str, deque[dict[str, Any]]] = {
            k: deque(maxlen=n) for k, n in sizes.items()
        }
        self._seq = 0
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def _add(self, bucket: str, entry: dict[str, Any]) -> dict[str, Any]:
        self._seq += 1
        entry = {"seq": self._seq, "at": datetime.now(UTC).isoformat(), **entry}
        self._buckets[bucket].append(entry)
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(entry)
            except asyncio.QueueFull:
                pass
        return entry

    def record(self, broker: str, channel: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Publikacja komunikatu na temat/kolejkę."""
        return self._add(
            "message", {"kind": "message", "broker": broker, "channel": channel, **fields}
        )

    def record_log(
        self,
        broker: str,
        level: str,
        message: str,
        *,
        client: str = "",
        channel: str = "",
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Zdarzenie brokera (połączenie, metoda protokołu, błąd)."""
        clean = {k: v for k, v in (details or {}).items() if v is not None}
        return self._add(
            "debug" if level == "debug" else "log",
            {
                "kind": "log",
                "broker": broker,
                "level": level,
                "message": message,
                "client": client,
                "channel": channel,
                "details": _plain(clean),
            },
        )

    def snapshot(self, after: int = 0, limit: int = MAX_ENTRIES) -> list[dict[str, Any]]:
        """Wpisy z `seq > after` ze wszystkich buforów, od najstarszego; `limit` ostatnich."""
        rows = sorted(
            (e for b in self._buckets.values() for e in b if e["seq"] > after),
            key=lambda e: e["seq"],
        )
        return rows[-limit:] if limit > 0 else []

    def clear(self) -> None:
        for bucket in self._buckets.values():
            bucket.clear()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=_QUEUE_LIMIT)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    @property
    def subscribers(self) -> int:
        return len(self._subscribers)


feed = LiveFeed()


async def on_event(topic: str, view: dict[str, Any]) -> None:
    """Słuchacz publikacji na temat Kafki (`events.add_publish_listener`)."""
    feed.record(
        "kafka",
        topic,
        {
            "id": view.get("id"),
            "key": view.get("key"),
            "partition": view.get("partition"),
            "offset": view.get("offset"),
            "headers": view.get("headers") or {},
            "source": view.get("source") or "",
            "payload": view.get("payload"),
        },
    )


async def on_message(queue: str, view: dict[str, Any]) -> None:
    """Słuchacz komunikatu w kolejce Rabbit (`queues.add_publish_listener`)."""
    feed.record(
        "rabbit",
        queue,
        {
            "id": view.get("id"),
            "exchange": view.get("exchange", ""),
            "routing_key": view.get("routing_key", ""),
            "headers": view.get("headers") or {},
            "source": view.get("source") or "",
            "payload": view.get("payload"),
        },
    )


class FeedHandler(logging.Handler):
    """Wpisy loggerów brokerów (`app.core.brokerlog`) → zdarzenia w strumieniu na żywo."""

    def __init__(self, target: LiveFeed, broker: str) -> None:
        super().__init__(logging.DEBUG)
        self.target, self.broker = target, broker

    def emit(self, record: logging.LogRecord) -> None:
        try:
            live = getattr(record, "live", None) or {}
            details = dict(live.get("details") or {})
            if record.exc_info and record.exc_info[1] is not None:
                details["exception"] = repr(record.exc_info[1])
            self.target.record_log(
                self.broker,
                record.levelname.lower(),
                record.getMessage(),
                client=live.get("client", ""),
                channel=live.get("channel", ""),
                details=details,
            )
        except Exception:
            self.handleError(record)


def install(target: LiveFeed | None = None) -> None:
    """Podpina strumień pod loggery brokerów (idempotentnie) i włącza w nich poziom DEBUG.

    Konsola nie zalewa się rutyną: loggery freerest nie mają własnych handlerów konsoli, a domyślny
    `logging.lastResort` pokazuje tylko ostrzeżenia."""
    target = target or feed
    for name, broker in BROKER_LOGGERS.items():
        logger = logging.getLogger(name)
        if not any(isinstance(h, FeedHandler) and h.target is target for h in logger.handlers):
            logger.addHandler(FeedHandler(target, broker))
        logger.setLevel(logging.DEBUG)
