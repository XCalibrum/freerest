"""Wejście łącznika z tematu i kolejki (D37): komunikat na kanale wejściowym operacji B → `run_operation` → wynik
(albo zmapowany błąd) na temacie/kolejce odpowiedzi z tym samym `correlation_id`. Bez kanału odpowiedzi
błąd idzie do DLT tematu (`{temat}.DLT`) albo dead-letteringu kolejki."""

from typing import Any

from app.core import db
from app.core.errors import DomainError
from modules.connectors import safer
from modules.connectors.engine import Outbound, run_operation
from modules.connectors.models import ConnectorDef
from modules.connectors.service import list_all
from modules.events import dlt_slug, get_topic, publish_event
from modules.mapping import MISSING, get_path, set_path
from modules.queues import QueueMessage, dead_letter, get_queue_by_slug, publish_message


def _listening(
    conns: list[ConnectorDef], kind: str, key: str, channel: str
) -> list[tuple[ConnectorDef, dict[str, Any], dict[str, Any]]]:
    """(łącznik, usługa B, operacja B) słuchające na kanale."""
    return [
        (c, svc, op)
        for c in conns
        for svc in (c.exposed or {}).get("services") or []
        if svc.get("kind") == kind
        for op in svc.get("operations") or []
        if op.get(key) == channel
    ]


def _correlation(svc: dict[str, Any], message: dict[str, Any]) -> str:
    corr = svc.get("correlation") or {"header": "correlation_id"}
    if corr.get("field"):
        value = get_path(message.get("payload"), str(corr["field"]))
        return "" if value is MISSING or value is None else str(value)
    name = str(corr.get("header") or "correlation_id")
    props = message.get("properties") or {}
    headers = message.get("headers") or {}
    return str(
        headers.get(name) or (props.get("correlation_id") if name == "correlation_id" else "") or ""
    )


def _reply_body(svc: dict[str, Any], out: Outbound, cid: str) -> Any:
    corr = svc.get("correlation") or {}
    body = out.body
    if corr.get("field") and isinstance(body, dict):
        body = set_path(dict(body), str(corr["field"]), cid)
    return body


def _reply_headers(svc: dict[str, Any], out: Outbound, cid: str) -> dict[str, str]:
    corr = svc.get("correlation") or {}
    name = str(corr.get("header") or "correlation_id")
    return {name: cid, "correlation_id": cid, "status": str(out.status), "outcome": out.outcome}


def inbound(message: dict[str, Any]) -> dict[str, Any]:
    return {
        "method": "PUBLISH",
        "path": {},
        "query": {},
        "header": message.get("headers") or {},
        "body": message.get("payload"),
    }


async def _finish_kafka(
    s: Any,
    conn: ConnectorDef,
    svc: dict[str, Any],
    op: dict[str, Any],
    topic: str,
    message: dict[str, Any],
    out: Outbound,
) -> None:
    """Odpowiedź na temat odpowiedzi albo błąd do DLT tematu wejściowego."""
    cid = out.correlation_id
    reply = op.get("reply_topic")
    source = f"connector:{conn.slug}"
    try:
        if reply:
            await publish_event(
                s, reply, _reply_body(svc, out, cid), source, headers=_reply_headers(svc, out, cid)
            )
        elif not out.ok and await get_topic(s, dlt_slug(topic), required=False) is not None:
            headers = {**(message.get("headers") or {}), **_reply_headers(svc, out, cid)}
            await publish_event(
                s,
                dlt_slug(topic),
                {"input": message.get("payload"), "error": out.body},
                source,
                headers=headers,
            )
    except DomainError:
        return  # temat odpowiedzi niedostępny: przebieg i tak jest zapisany


async def _finish_rabbit(
    s: Any,
    conn: ConnectorDef,
    svc: dict[str, Any],
    op: dict[str, Any],
    queue: str,
    message: dict[str, Any],
    out: Outbound,
) -> None:
    """Odpowiedź na kolejkę odpowiedzi, ack przy sukcesie, dead-lettering przy błędzie."""
    msg = await s.get(QueueMessage, message.get("id"))
    cid = out.correlation_id
    reply = op.get("reply_queue")
    try:
        if reply:
            props = {"correlation_id": cid, "headers": _reply_headers(svc, out, cid)}
            await publish_message(
                s, reply, _reply_body(svc, out, cid), f"connector:{conn.slug}", properties=props
            )
            if msg is not None:
                msg.state = "acked"
        elif out.ok:
            if msg is not None:
                msg.state = "acked"
        else:
            queue_def = await get_queue_by_slug(s, queue, required=False)
            if queue_def is not None and msg is not None:
                await dead_letter(s, queue_def, msg, "rejected")
    except DomainError:
        if msg is not None:
            msg.state = "ready"  # odpowiedź nie poszła: komunikat wraca do kolejki
    await s.commit()


async def finish(
    s: Any,
    conn: ConnectorDef,
    source: str,
    op_id: str,
    channel: str,
    message: dict[str, Any],
    out: Outbound,
) -> None:
    """Domknięcie obsłużonego komunikatu (też po odroczeniu przez safer)."""
    svc, op = next(
        (
            (svc, op)
            for svc in (conn.exposed or {}).get("services") or []
            for op in svc.get("operations") or []
            if op.get("id") == op_id
        ),
        ({}, {}),
    )
    if source == "kafka":
        await _finish_kafka(s, conn, svc, op, channel, message, out)
    else:
        await _finish_rabbit(s, conn, svc, op, channel, message, out)


async def _run(
    s: Any,
    conn: ConnectorDef,
    svc: dict[str, Any],
    op: dict[str, Any],
    source: str,
    channel: str,
    message: dict[str, Any],
) -> Outbound | None:
    """Wykonuje operację. `None` = komunikat odłożony przez safer (system docelowy niedostępny albo
    wcześniejsze komunikaty łącznika jeszcze czekają)."""
    cid = _correlation(svc, message)
    defer = dict(
        op_id=op["id"], source=source, channel=channel, correlation_id=cid, message=message
    )
    if safer.enabled(conn) and await safer.has_open(s, conn):
        await safer.defer(s, conn, **defer)
        return None
    out = await run_operation(
        s, conn, op["id"], inbound(message), source=source, correlation_id=cid
    )
    if safer.enabled(conn) and safer.unavailable(out):
        await safer.defer(s, conn, **{**defer, "correlation_id": out.correlation_id}, out=out)
        return None
    return out


async def on_event(topic: str, message: dict[str, Any]) -> None:
    """Słuchacz `events`: operacje B z wejściem `kafka` na tym temacie."""
    async with db.holder.sessionmaker() as s:
        for conn, svc, op in _listening(await list_all(s), "kafka", "topic", topic):
            if message.get("source") == f"connector:{conn.slug}":
                continue  # własna publikacja łącznika: bez pętli
            out = await _run(s, conn, svc, op, "kafka", topic, message)
            if out is not None:
                await _finish_kafka(s, conn, svc, op, topic, message, out)


async def on_message(queue: str, message: dict[str, Any]) -> None:
    """Słuchacz `queues`: operacje B z wejściem `rabbit` na tej kolejce (komunikat konsumowany przez łącznik)."""
    async with db.holder.sessionmaker() as s:
        for conn, svc, op in _listening(await list_all(s), "rabbit", "queue", queue):
            if message.get("source") == f"connector:{conn.slug}":
                continue
            msg = await s.get(QueueMessage, message.get("id"))
            if msg is None or msg.state != "ready":
                continue
            msg.state, msg.consumer = "unacked", f"connector:{conn.slug}"
            await s.commit()
            out = await _run(s, conn, svc, op, "rabbit", queue, message)
            if out is None:
                msg.state = "acked"  # skonsumowany, trzyma go safer łącznika
                await s.commit()
            else:
                await _finish_rabbit(s, conn, svc, op, queue, message, out)
            break  # jeden konsument na komunikat
