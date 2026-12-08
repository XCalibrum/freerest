"""Cel Kafka: wbudowany broker freerest (`publish_event`) albo zewnętrzny (aiokafka, SASL PLAIN z `basic`).

Request-reply (D37): nagłówki `correlation_id` i `reply_to`, czekanie na rekord z tą samą korelacją
na temacie odpowiedzi do `timeout`. Brak odpowiedzi = `timeout`."""

import asyncio
import json
import time
from typing import Any

from sqlalchemy import select

from app.core import db
from app.core.errors import DomainError
from modules.connectors.transports import TargetResult
from modules.connectors.transports.broker import (
    POLL_S,
    correlation_id,
    decode,
    from_domain_error,
    no_reply,
    published,
    rendered_headers,
    replied,
    text,
)
from modules.credentials import ResolvedCredential
from modules.events import EventLog, publish_event
from modules.mapping import render

_producers: dict[tuple[str, str], Any] = {}


async def _wait_internal(topic: str, cid: str, timeout: float) -> EventLog | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        async with db.holder.sessionmaker() as s:
            rows = await s.scalars(
                select(EventLog)
                .where(EventLog.topic_slug == topic)
                .order_by(EventLog.occurred_at.desc())
                .limit(500)
            )
            hit = next(
                (r for r in rows if (r.headers_json or {}).get("correlation_id") == cid), None
            )
        if hit is not None:
            return hit
        await asyncio.sleep(POLL_S)
    return None


def _client_options(bootstrap: str, cred: ResolvedCredential | None) -> dict[str, Any]:
    opts: dict[str, Any] = {"bootstrap_servers": bootstrap}
    if cred is not None and cred.kind == "basic":
        opts |= {
            "security_protocol": "SASL_PLAINTEXT",
            "sasl_mechanism": "PLAIN",
            "sasl_plain_username": cred.secret["username"],
            "sasl_plain_password": cred.secret["password"],
        }
    return opts


async def _producer(bootstrap: str, cred: ResolvedCredential | None, timeout: float) -> Any:
    from aiokafka import AIOKafkaProducer

    key = (bootstrap, cred.id if cred else "")
    producer = _producers.get(key)
    if producer is None:
        producer = AIOKafkaProducer(
            **_client_options(bootstrap, cred), request_timeout_ms=int(timeout * 1000)
        )
        await asyncio.wait_for(producer.start(), timeout)
        _producers[key] = producer
    return producer


async def close_producers() -> None:
    for producer in list(_producers.values()):
        try:
            await producer.stop()
        except Exception:  # noqa: S112 (zamykanie przy wyłączaniu aplikacji)
            continue
    _producers.clear()


async def _external(
    target: dict[str, Any],
    payload: Any,
    key: str | None,
    headers: dict[str, str],
    cred: Any,
    timeout: float,
    cid: str,
) -> TargetResult:
    from aiokafka import AIOKafkaConsumer
    from aiokafka.errors import KafkaError, KafkaTimeoutError

    started = time.monotonic()
    request = {
        "bootstrap": target["bootstrap"],
        "topic": target["topic"],
        "key": key,
        "headers": headers,
        "body": payload,
    }
    reply = (target.get("reply") or {}).get("topic")
    consumer = None
    try:
        if reply:
            consumer = AIOKafkaConsumer(
                reply,
                **_client_options(target["bootstrap"], cred),
                auto_offset_reset="earliest",
                group_id=None,
            )
            await asyncio.wait_for(consumer.start(), timeout)
        producer = await _producer(target["bootstrap"], cred, timeout)
        meta = await asyncio.wait_for(
            producer.send_and_wait(
                target["topic"],
                json.dumps(payload, ensure_ascii=False).encode(),
                key=key.encode() if key else None,
                headers=[(k, v.encode()) for k, v in headers.items()],
            ),
            timeout,
        )
        if consumer is None:
            info = {
                "messageId": f"{meta.topic}-{meta.partition}-{meta.offset}",
                "topic": meta.topic,
                "partition": meta.partition,
                "offset": meta.offset,
            }
            return published(started, request, info, cid)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            batch = await consumer.getmany(timeout_ms=200)
            for records in batch.values():
                for rec in records:
                    rec_headers = {k: v.decode(errors="replace") for k, v in rec.headers or []}
                    if rec_headers.get("correlation_id") == cid:
                        return replied(started, request, decode(rec.value), rec_headers)
        return no_reply(started, request, f"temacie {reply}", timeout)
    except (TimeoutError, KafkaTimeoutError):
        return TargetResult(
            outcome="timeout", message="Serwer tematów nie odpowiedział w czasie.", request=request
        )
    except (KafkaError, OSError) as exc:
        return TargetResult(
            outcome="connection",
            message=f"Brak połączenia z serwerem tematów ({type(exc).__name__}).",
            request=request,
        )
    finally:
        if consumer is not None:
            await consumer.stop()


class KafkaTransport:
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
        key = text(render(target.get("key"), ctx)) if target.get("key") else None
        headers = rendered_headers(target.get("headers"), ctx) | {"correlation_id": cid}
        reply = (target.get("reply") or {}).get("topic")
        if reply:
            headers["reply_to"] = reply
        if not target.get("internal", True):
            return await _external(target, payload, key or None, headers, cred, timeout, cid)
        started = time.monotonic()
        request = {"topic": target.get("topic"), "key": key, "headers": headers, "body": payload}
        try:
            async with db.holder.sessionmaker() as s:
                entry = await publish_event(
                    s,
                    str(target.get("topic")),
                    payload,
                    f"connector:{ctx.get('connector', '')}",
                    key=key,
                    headers=headers,
                )
                meta = {
                    "messageId": f"{entry.topic_slug}-{entry.partition}-{entry.offset}",
                    "topic": entry.topic_slug,
                    "partition": entry.partition,
                    "offset": entry.offset,
                }
        except DomainError as exc:
            return from_domain_error(exc, started, request)
        if not reply:
            return published(started, request, meta, cid)
        hit = await _wait_internal(reply, cid, timeout)
        if hit is None:
            return no_reply(started, request, f"temacie {reply}", timeout)
        return replied(started, request, hit.payload_json, hit.headers_json)
