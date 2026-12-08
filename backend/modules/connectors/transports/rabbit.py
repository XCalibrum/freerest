"""Cel RabbitMQ: wbudowany broker freerest (`publish_message`/`publish_to_exchange`) albo zewnętrzny
(aio-pika z potwierdzeniem wydawcy, `basic` w adresie). Odrzucenie przez broker = `http_error` z kodem AMQP.

Request-reply (D37): właściwości `correlation_id` i `reply_to`, czekanie na komunikat z tą samą korelacją
w kolejce odpowiedzi do `timeout`."""

import asyncio
import json
import time
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from sqlalchemy import select

from app.core import db
from app.core.errors import DomainError
from modules.connectors.transports import TargetResult
from modules.connectors.transports.broker import (
    POLL_S,
    correlation_id,
    decode,
    elapsed_ms,
    from_domain_error,
    no_reply,
    published,
    rendered_headers,
    replied,
)
from modules.credentials import ResolvedCredential
from modules.queues import QueueMessage, get_exchange, publish_message, publish_to_exchange

NO_ROUTE = 312
_connections: dict[str, Any] = {}


def _corr(msg: QueueMessage) -> str:
    props = msg.properties_json or {}
    return str(
        props.get("correlation_id") or (props.get("headers") or {}).get("correlation_id") or ""
    )


async def _wait_internal(queue: str, cid: str, timeout: float) -> QueueMessage | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        async with db.holder.sessionmaker() as s:
            rows = await s.scalars(
                select(QueueMessage)
                .where(QueueMessage.queue_slug == queue, QueueMessage.state == "ready")
                .order_by(QueueMessage.delivered_at.desc())
                .limit(500)
            )
            hit = next((m for m in rows if _corr(m) == cid), None)
            if hit is not None:
                hit.state = "acked"
                hit.consumer = "connector-reply"
                await s.commit()
                return hit
        await asyncio.sleep(POLL_S)
    return None


def with_credentials(url: str, cred: ResolvedCredential | None) -> str:
    if cred is None or cred.kind != "basic":
        return url
    parts = urlsplit(url)
    user = f"{quote(cred.secret['username'], safe='')}:{quote(cred.secret['password'], safe='')}"
    host = parts.hostname or ""
    netloc = f"{user}@{host}" + (f":{parts.port}" if parts.port else "")
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


async def close_connections() -> None:
    for conn in list(_connections.values()):
        try:
            await conn.close()
        except Exception:  # noqa: S112 (zamykanie przy wyłączaniu aplikacji)
            continue
    _connections.clear()


async def _external(
    target: dict[str, Any], payload: Any, props: dict[str, Any], cred: Any, timeout: float, cid: str
) -> TargetResult:
    import aio_pika
    from aio_pika.exceptions import AMQPError, DeliveryError

    started = time.monotonic()
    shown_url = target["url"].split("@")[-1]
    request = {
        "url": shown_url,
        "exchange": target.get("exchange", ""),
        "routing_key": target.get("routing_key", ""),
        "properties": props,
        "body": payload,
    }
    url = with_credentials(target["url"], cred)
    try:
        conn = _connections.get(url)
        if conn is None or conn.is_closed:
            conn = await asyncio.wait_for(aio_pika.connect_robust(url), timeout)
            _connections[url] = conn
        channel = await conn.channel(publisher_confirms=True)
        try:
            exchange = (
                await channel.get_exchange(target["exchange"])
                if target.get("exchange")
                else channel.default_exchange
            )
            reply_queue = None
            if (target.get("reply") or {}).get("queue"):
                reply_queue = await channel.get_queue(target["reply"]["queue"])
            message = aio_pika.Message(
                body=json.dumps(payload, ensure_ascii=False).encode(),
                content_type="application/json",
                correlation_id=cid,
                reply_to=props.get("reply_to"),
                headers=props.get("headers") or {},
            )
            await asyncio.wait_for(
                exchange.publish(
                    message, routing_key=target.get("routing_key", ""), mandatory=True
                ),
                timeout,
            )
            if reply_queue is None:
                return published(
                    started,
                    request,
                    {"messageId": cid, "routing_key": target.get("routing_key", "")},
                    cid,
                )
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                got = await reply_queue.get(fail=False)
                if got is not None:
                    await got.ack()
                    if got.correlation_id == cid:
                        return replied(started, request, decode(got.body), dict(got.headers or {}))
                else:
                    await asyncio.sleep(POLL_S)
            return no_reply(started, request, f"kolejce {target['reply']['queue']}", timeout)
        finally:
            await channel.close()
    except DeliveryError as exc:
        code = getattr(getattr(exc, "frame", None), "reply_code", NO_ROUTE) or NO_ROUTE
        return TargetResult(
            outcome="http_error",
            status=int(code),
            message="Serwer odrzucił komunikat (brak trasy).",
            duration_ms=elapsed_ms(started),
            request=request,
        )
    except TimeoutError:
        return TargetResult(
            outcome="timeout",
            message="Serwer kolejek nie odpowiedział w czasie.",
            duration_ms=elapsed_ms(started),
            request=request,
        )
    except (AMQPError, OSError) as exc:
        return TargetResult(
            outcome="connection",
            message=f"Brak połączenia z serwerem kolejek ({type(exc).__name__}).",
            duration_ms=elapsed_ms(started),
            request=request,
        )


class RabbitTransport:
    async def call(
        self,
        target: dict[str, Any],
        payload: Any,
        cred: ResolvedCredential | None,
        timeout: float,
        ctx: dict[str, Any] | None = None,
    ) -> TargetResult:
        ctx = {**(ctx or {}), "payload": payload}
        cid = correlation_id(ctx)
        props: dict[str, Any] = {**(target.get("properties") or {}), "correlation_id": cid}
        props["headers"] = rendered_headers((target.get("properties") or {}).get("headers"), ctx)
        reply = (target.get("reply") or {}).get("queue")
        if reply:
            props["reply_to"] = reply
        if not target.get("internal", True):
            return await _external(target, payload, props, cred, timeout, cid)
        started = time.monotonic()
        exchange, rk = str(target.get("exchange") or ""), str(target.get("routing_key") or "")
        request = {"exchange": exchange, "routing_key": rk, "properties": props, "body": payload}
        try:
            async with db.holder.sessionmaker() as s:
                if exchange and await get_exchange(s, exchange) is None:
                    raise DomainError(
                        "queues.exchange_not_found", f"Exchange „{exchange}” nie istnieje.", 404
                    )
                if exchange:
                    routed = await publish_to_exchange(
                        s,
                        exchange,
                        rk,
                        payload,
                        properties=props,
                        source=f"connector:{ctx.get('connector', '')}",
                    )
                    if not routed.get("routed"):
                        return TargetResult(
                            outcome="http_error",
                            status=NO_ROUTE,
                            message="Serwer odrzucił komunikat: brak trasy (NO_ROUTE).",
                            duration_ms=elapsed_ms(started),
                            request=request,
                        )
                    meta = {"messageId": cid, "queues": routed.get("routed")}
                else:
                    msg = await publish_message(
                        s, rk, payload, f"connector:{ctx.get('connector', '')}", properties=props
                    )
                    meta = {"messageId": msg.id, "queue": msg.queue_slug}
        except DomainError as exc:
            return from_domain_error(exc, started, request)
        if not reply:
            return published(started, request, meta, cid)
        hit = await _wait_internal(reply, cid, timeout)
        if hit is None:
            return no_reply(started, request, f"kolejce {reply}", timeout)
        return replied(
            started, request, hit.payload_json, (hit.properties_json or {}).get("headers") or {}
        )
