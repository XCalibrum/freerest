"""Log metod AMQP do strumienia na żywo: deklaracje, bindingi, konsumenci, ack/nack, błędy kanałów."""

import logging
from typing import Any

from app.core.brokerlog import RABBIT, note

#: metody ważne dla człowieka (INFO); reszta to rutyna klienta (DEBUG)
NOTABLE = {
    "exchange.declare",
    "exchange.delete",
    "queue.declare",
    "queue.bind",
    "queue.unbind",
    "queue.purge",
    "queue.delete",
    "basic.consume",
    "basic.cancel",
    "basic.nack",
    "basic.reject",
    "basic.recover",
}
#: argumenty pokazywane w treści wpisu (reszta w szczegółach)
SHOWN = (
    "queue",
    "exchange",
    "routing_key",
    "type",
    "consumer_tag",
    "delivery_tag",
    "prefetch_count",
)


def channel_of(ch: Any, name: str, args: dict[str, Any]) -> str:
    """Kolejka albo exchange, którego dotyczy metoda; dla ack/nack z niepotwierdzonego dostarczenia."""
    if args.get("queue"):
        return str(args["queue"])
    if name in ("basic.ack", "basic.nack", "basic.reject") and ch is not None:
        tracked = ch.unacked.get(args.get("delivery_tag"))
        if tracked:
            return str(tracked[0])
    return str(args.get("exchange") or "")


def method(source: str, number: int, name: str, args: dict[str, Any], channel: str) -> None:
    level = logging.INFO if name in NOTABLE else logging.DEBUG
    if name == "basic.publish" or not RABBIT.isEnabledFor(level):
        return  # publikacja ma własny wpis (komunikat) w strumieniu
    shown = [f"{k}={args[k]}" for k in SHOWN if args.get(k) not in (None, "")]
    if name in ("basic.nack", "basic.reject"):
        shown.append("requeue" if args.get("requeue") else "bez requeue → DLX/odrzucenie")
    if name == "queue.declare":
        flags = [f for f in ("durable", "exclusive", "auto_delete", "passive") if args.get(f)]
        shown.extend(flags)
    details = {
        k: v
        for k, v in args.items()
        if k not in ("ticket", "no_wait", "nowait") and v not in (None, "", {})
    }
    note(
        RABBIT,
        level,
        " ".join([name, *shown]),
        client=source,
        channel=channel,
        amqp_channel=number,
        **{"args": details},
    )


def channel_error(source: str, number: int, name: str, code: int, text: str, channel: str) -> None:
    note(
        RABBIT,
        logging.WARNING,
        f"{name}: {text} ({code})",
        client=source,
        channel=channel,
        amqp_channel=number,
    )
