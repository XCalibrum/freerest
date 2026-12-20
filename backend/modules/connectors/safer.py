"""„Safer” łącznika: komunikat skonsumowany z tematu/kolejki, którego nie dało się przekazać, bo system docelowy
jest NIEDOSTĘPNY (`timeout`, `connection`), trafia do trwałej kolejki zamiast przepaść. Błąd zwrócony przez system
docelowy (np. 404, 500, SOAP Fault) niedostępnością nie jest i idzie zwykłą drogą (odpowiedź, DLT/DLQ).

Kolejność: odłożone komunikaty łącznika wracają do obiegu od najstarszego; dopóki najstarszy nie przejdzie,
nowe nie wyprzedzają go (trafiają za nim). Po `max_attempts` nieudanych próbach wpis dostaje stan `failed`:
zostaje do ręcznej decyzji (ponów albo usuń) i nie blokuje kolejnych."""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select

from app.core import db
from app.core.db import utcnow
from app.core.errors import DomainError
from modules.connectors.engine import Outbound, run_operation
from modules.connectors.models import ConnectorDef, SaferEntry
from modules.connectors.service import get, safer_settings

log = logging.getLogger(__name__)
UNAVAILABLE = ("timeout", "connection")
TICK_SECONDS = 2.0

_lock = asyncio.Lock()
_task: asyncio.Task | None = None


def enabled(conn: ConnectorDef) -> bool:
    return bool(safer_settings(conn)["enabled"])


def unavailable(out: Outbound) -> bool:
    return out.outcome in UNAVAILABLE


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _describe(out: Outbound) -> str:
    error = out.body.get("error") if isinstance(out.body, dict) else None
    message = error.get("message") if isinstance(error, dict) else ""
    return f"{out.outcome}: {message}" if message else out.outcome


async def has_open(session: Any, conn: ConnectorDef) -> bool:
    """Czy łącznik ma czekające wpisy (wtedy nowy komunikat staje w kolejce za nimi)."""
    stmt = select(func.count()).where(
        SaferEntry.connector_id == conn.id, SaferEntry.state == "pending"
    )
    return bool(await session.scalar(stmt))


async def defer(
    session: Any,
    conn: ConnectorDef,
    *,
    op_id: str,
    source: str,
    channel: str,
    correlation_id: str,
    message: dict[str, Any],
    out: Outbound | None = None,
) -> SaferEntry:
    """Odkłada komunikat. Z `out` (próba już była) liczymy ją jako pierwszą nieudaną."""
    cfg = safer_settings(conn)
    now = utcnow()
    entry = SaferEntry(
        owner_id=conn.owner_id,
        connector_id=conn.id,
        operation=op_id,
        source=source,
        channel=channel,
        correlation_id=correlation_id,
        message=message,
        attempts=1 if out else 0,
        last_error=_describe(out) if out else "",
        last_attempt_at=now if out else None,
        next_attempt_at=now + timedelta(seconds=cfg["retry_interval_s"]) if out else now,
    )
    if out and entry.attempts >= cfg["max_attempts"]:
        entry.state = "failed"
    session.add(entry)
    await session.commit()
    return entry


async def list_entries(session: Any, ref: str) -> list[SaferEntry]:
    conn = await get(session, ref)
    stmt = select(SaferEntry).where(SaferEntry.connector_id == conn.id)
    return list(await session.scalars(stmt.order_by(SaferEntry.created_at, SaferEntry.id)))


async def _entry(session: Any, ref: str, entry_id: str) -> tuple[ConnectorDef, SaferEntry]:
    conn = await get(session, ref)
    entry = await session.get(SaferEntry, entry_id)
    if entry is None or entry.connector_id != conn.id:
        raise DomainError(
            "connectors.safer_not_found", "Nie ma takiego odłożonego komunikatu.", 404
        )
    return conn, entry


async def remove_entry(session: Any, ref: str, entry_id: str) -> None:
    _, entry = await _entry(session, ref, entry_id)
    await session.delete(entry)
    await session.commit()


async def clear(session: Any, ref: str, state: str = "failed") -> int:
    conn = await get(session, ref)
    stmt = delete(SaferEntry).where(SaferEntry.connector_id == conn.id)
    if state:
        stmt = stmt.where(SaferEntry.state == state)
    result = await session.execute(stmt)
    await session.commit()
    return int(result.rowcount or 0)


async def retry_now(session: Any, ref: str, entry_id: str) -> SaferEntry | None:
    """Ręczna próba: wpis wraca do kolejki jako najstarszy do ponowienia i wykonuje się od razu.
    Zwraca wpis, który nadal czeka albo `None`, gdy komunikat został przekazany."""
    conn, entry = await _entry(session, ref, entry_id)
    entry.state, entry.attempts, entry.next_attempt_at = "pending", 0, utcnow()
    await session.commit()
    async with _lock:
        await _attempt(session, conn, entry)
    return await session.get(SaferEntry, entry_id)


async def _attempt(session: Any, conn: ConnectorDef, entry: SaferEntry) -> bool:
    """Jedna próba przekazania. `True` = komunikat obsłużony (wpis usunięty), `False` = nadal niedostępny."""
    from modules.connectors import listeners  # import leniwy: listeners korzysta z tego modułu

    message = entry.message
    out = await run_operation(
        session,
        conn,
        entry.operation,
        listeners.inbound(message),
        source=entry.source,
        correlation_id=entry.correlation_id,
    )
    cfg = safer_settings(conn)
    entry.attempts += 1
    entry.last_attempt_at = utcnow()
    if unavailable(out):
        entry.last_error = _describe(out)
        entry.next_attempt_at = utcnow() + timedelta(seconds=cfg["retry_interval_s"])
        if entry.attempts >= cfg["max_attempts"]:
            entry.state = "failed"
        await session.commit()
        return False
    await listeners.finish(
        session, conn, entry.source, entry.operation, entry.channel, message, out
    )
    await session.delete(entry)
    await session.commit()
    return True


async def process_due(session: Any, now: datetime | None = None) -> int:
    """Jeden obieg: dla każdego łącznika próbuje od najstarszego wpisu `pending`; zatrzymuje się na pierwszym
    niedostępnym albo jeszcze nieodległym w czasie (kolejność). Zwraca liczbę przekazanych komunikatów."""
    now = now or utcnow()
    delivered = 0
    async with _lock:
        rows = list(
            await session.scalars(
                select(SaferEntry)
                .where(SaferEntry.state == "pending")
                .order_by(SaferEntry.created_at, SaferEntry.id)
            )
        )
        conns: dict[str, ConnectorDef | None] = {}
        stopped: set[str] = set()
        for entry in rows:
            cid = entry.connector_id
            if cid in stopped:
                continue
            if cid not in conns:
                conns[cid] = await session.get(ConnectorDef, cid)
            conn = conns[cid]
            if conn is None or not conn.enabled:
                stopped.add(cid)
                continue
            if _aware(entry.next_attempt_at) > now:
                stopped.add(cid)
                continue
            if await _attempt(session, conn, entry):
                delivered += 1
            elif entry.state == "pending":
                stopped.add(cid)  # najstarszy nie przeszedł: młodsze nie wyprzedzają
    return delivered


async def _loop() -> None:
    while True:
        await asyncio.sleep(TICK_SECONDS)
        try:
            async with db.holder.sessionmaker() as session:
                await process_due(session)
        except asyncio.CancelledError:
            raise
        except Exception:  # pętla ma przeżyć błąd pojedynczego obiegu
            log.exception("safer: błąd obiegu ponowień")


def start_safer() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())


async def stop_safer() -> None:
    global _task
    if _task and not _task.done():
        _task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _task
    _task = None
