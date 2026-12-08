"""Koordynator grup konsumentów (protokół „classic”) w pamięci brokera.

Stany grupy jak w Kafce: Empty → PreparingRebalance → CompletingRebalance → Stable. Rebalans zbiera
ponowne JoinGroup wszystkich członków (albo czeka `rebalance.timeout.ms` i usuwa spóźnionych), lider grupy
liczy przydział partycji po stronie klienta i oddaje go w SyncGroup. Członek bez heartbeatu przez
`session.timeout.ms` wypada, a reszta przechodzi rebalans. Zatwierdzone offsety są w bazie (`events`).
"""

import asyncio
import contextlib
import struct
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from modules.kafka_wire.common import (
    ILLEGAL_GENERATION,
    INCONSISTENT_GROUP_PROTOCOL,
    NONE,
    REBALANCE_IN_PROGRESS,
    UNKNOWN_MEMBER_ID,
)

INITIAL_DELAY = 0.3  # jak group.initial.rebalance.delay.ms, krócej — to mock do testów


def _topics_of(data: bytes, with_partitions: bool) -> dict[str, list[int]]:
    """Tematy (i partycje) z ConsumerProtocolSubscription / ConsumerProtocolAssignment;
    nieczytelne bajty (inny protokół niż `consumer`) dają pusty wynik."""
    out: dict[str, list[int]] = {}
    try:
        pos = 2  # wersja
        (n,) = struct.unpack_from(">i", data, pos)
        pos += 4
        for _ in range(max(n, 0)):
            (size,) = struct.unpack_from(">h", data, pos)
            name = data[pos + 2 : pos + 2 + size].decode()
            pos += 2 + size
            parts: list[int] = []
            if with_partitions:
                (k,) = struct.unpack_from(">i", data, pos)
                parts = list(struct.unpack_from(f">{max(k, 0)}i", data, pos + 4))
                pos += 4 + 4 * max(k, 0)
            out[name] = parts
    except (struct.error, UnicodeDecodeError):
        return {}
    return out


@dataclass
class Member:
    member_id: str
    client_id: str
    host: str
    session_ms: int
    rebalance_ms: int
    protocols: list[tuple[str, bytes]]
    assignment: bytes = b""
    last_seen: float = field(default_factory=time.monotonic)
    join_waiter: asyncio.Future | None = None
    sync_waiter: asyncio.Future | None = None


@dataclass
class Group:
    group_id: str
    state: str = "Empty"
    generation: int = 0
    protocol_type: str = ""
    protocol: str = ""
    leader: str = ""
    members: dict[str, Member] = field(default_factory=dict)
    task: asyncio.Task | None = None


class Coordinator:
    def __init__(self) -> None:
        self.groups: dict[str, Group] = {}
        self._sweeper: asyncio.Task | None = None

    def close(self) -> None:
        for task in [self._sweeper, *(g.task for g in self.groups.values())]:
            if task:
                task.cancel()

    def topic_view(self, topic: str) -> list[dict[str, Any]]:
        """Aktywne grupy czytające `topic` (subskrypcja albo przydział) — dla UI tematu, także
        przed pierwszym zatwierdzonym offsetem."""
        out = []
        for g in self.groups.values():
            members = []
            for m in g.members.values():
                assigned = _topics_of(m.assignment, True)
                subscribed = _topics_of(dict(m.protocols).get(g.protocol, b""), False)
                if not subscribed and m.protocols:
                    subscribed = _topics_of(m.protocols[0][1], False)
                if topic in assigned or topic in subscribed:
                    members.append(
                        {
                            "client": m.client_id,
                            "host": m.host,
                            "partitions": sorted(assigned.get(topic, [])),
                        }
                    )
            if members:
                out.append({"group": g.group_id, "state": g.state, "members": members})
        return out

    # --- JoinGroup / rebalans -------------------------------------------------------------
    async def join(self, req: dict[str, Any], client_id: str, host: str) -> dict[str, Any]:
        self._ensure_sweeper()
        g = self.groups.setdefault(req["group_id"], Group(req["group_id"]))
        member_id = req["member_id"] or f"{client_id or 'konsument'}-{uuid.uuid4().hex[:12]}"
        if req["member_id"] and member_id not in g.members:
            return {"error_code": UNKNOWN_MEMBER_ID, "generation_id": -1, "member_id": ""}
        if g.members and g.protocol_type and req["protocol_type"] != g.protocol_type:
            return {
                "error_code": INCONSISTENT_GROUP_PROTOCOL,
                "generation_id": -1,
                "member_id": member_id,
            }
        g.protocol_type = req["protocol_type"]
        m = g.members.get(member_id) or Member(member_id, client_id, host, 0, 0, [])
        m.session_ms = req["session_timeout_ms"]
        m.rebalance_ms = req.get("rebalance_timeout_ms") or req["session_timeout_ms"]
        m.protocols = [(p["name"], p["metadata"] or b"") for p in req["protocols"] or []]
        m.last_seen = time.monotonic()
        m.join_waiter = asyncio.get_running_loop().create_future()
        g.members[member_id] = m
        self._start_rebalance(g)
        return await m.join_waiter

    def _start_rebalance(self, g: Group) -> None:
        if g.state == "PreparingRebalance":
            return
        initial = g.state == "Empty"
        g.state = "PreparingRebalance"
        for m in g.members.values():
            if m.sync_waiter and not m.sync_waiter.done():
                m.sync_waiter.set_result({"error_code": REBALANCE_IN_PROGRESS, "assignment": b""})
        g.task = asyncio.create_task(self._rebalance(g, initial))

    async def _rebalance(self, g: Group, initial: bool) -> None:
        if initial:
            await asyncio.sleep(INITIAL_DELAY)
        timeout = max((m.rebalance_ms for m in g.members.values()), default=0) / 1000
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not all(m.join_waiter for m in g.members.values()):
            await asyncio.sleep(0.05)
        for mid in [mid for mid, m in g.members.items() if not m.join_waiter]:
            del g.members[mid]  # nie wrócił na rebalans
        self._complete(g)

    def _complete(self, g: Group) -> None:
        if not g.members:
            g.state, g.leader = "Empty", ""
            return
        g.generation += 1
        first = next(iter(g.members.values()))
        names = [n for n, _ in first.protocols]
        common = [n for n in names if all(n in dict(m.protocols) for m in g.members.values())]
        g.protocol = common[0] if common else (names[0] if names else "")
        if g.leader not in g.members:
            g.leader = first.member_id
        g.state = "CompletingRebalance"
        listing = [
            {"member_id": m.member_id, "metadata": dict(m.protocols).get(g.protocol, b"")}
            for m in g.members.values()
        ]
        for m in g.members.values():
            m.last_seen = time.monotonic()
            if m.join_waiter and not m.join_waiter.done():
                m.join_waiter.set_result(
                    {
                        "error_code": NONE,
                        "generation_id": g.generation,
                        "protocol_type": g.protocol_type,
                        "protocol_name": g.protocol,
                        "leader": g.leader,
                        "member_id": m.member_id,
                        "members": listing if m.member_id == g.leader else [],
                    }
                )
            m.join_waiter = None

    # --- SyncGroup / Heartbeat / LeaveGroup -----------------------------------------------
    def _check(self, group_id: str, member_id: str, generation: int) -> tuple[int, Group | None]:
        g = self.groups.get(group_id)
        if g is None or member_id not in g.members:
            return UNKNOWN_MEMBER_ID, g
        if g.state == "PreparingRebalance":
            return REBALANCE_IN_PROGRESS, g
        if generation != g.generation:
            return ILLEGAL_GENERATION, g
        return NONE, g

    async def sync(self, req: dict[str, Any]) -> dict[str, Any]:
        err, g = self._check(req["group_id"], req["member_id"], req["generation_id"])
        if err or g is None:
            return {"error_code": err, "assignment": b""}
        m = g.members[req["member_id"]]
        m.last_seen = time.monotonic()
        base = {"error_code": NONE, "protocol_type": g.protocol_type, "protocol_name": g.protocol}
        if g.state == "Stable":
            return {**base, "assignment": m.assignment}
        if m.member_id == g.leader:
            given = {a["member_id"]: a["assignment"] or b"" for a in req["assignments"] or []}
            for other in g.members.values():
                other.assignment = given.get(other.member_id, b"")
            g.state = "Stable"
            for other in g.members.values():
                if other.sync_waiter and not other.sync_waiter.done():
                    other.sync_waiter.set_result({**base, "assignment": other.assignment})
                other.sync_waiter = None
            return {**base, "assignment": m.assignment}
        m.sync_waiter = asyncio.get_running_loop().create_future()
        try:
            return await asyncio.wait_for(m.sync_waiter, timeout=max(m.session_ms, 1000) / 1000)
        except TimeoutError:
            return {"error_code": REBALANCE_IN_PROGRESS, "assignment": b""}

    def heartbeat(self, req: dict[str, Any]) -> int:
        err, g = self._check(req["group_id"], req["member_id"], req["generation_id"])
        if g is not None and req["member_id"] in g.members:
            g.members[req["member_id"]].last_seen = time.monotonic()
        return err

    def leave(self, group_id: str, member_ids: list[str]) -> list[int]:
        g = self.groups.get(group_id)
        codes = []
        for mid in member_ids:
            if g is None or mid not in g.members:
                codes.append(UNKNOWN_MEMBER_ID)
                continue
            del g.members[mid]
            codes.append(NONE)
        if g is not None:
            self._after_change(g)
        return codes

    def force_rebalance(self, group_id: str) -> None:
        """Reset offsetów z UI: członkowie dostaną REBALANCE_IN_PROGRESS i po ponownym wejściu
        pobiorą nowe zatwierdzone offsety."""
        g = self.groups.get(group_id)
        if g is not None and g.members:
            self._start_rebalance(g)

    def _after_change(self, g: Group) -> None:
        if g.members:
            self._start_rebalance(g)
        elif g.state != "PreparingRebalance":
            g.state, g.leader = "Empty", ""

    # --- wygasanie sesji ------------------------------------------------------------------
    def _ensure_sweeper(self) -> None:
        if self._sweeper is None or self._sweeper.done():
            self._sweeper = asyncio.create_task(self._sweep())

    async def _sweep(self) -> None:
        with contextlib.suppress(asyncio.CancelledError):
            while True:
                await asyncio.sleep(0.5)
                now = time.monotonic()
                for g in list(self.groups.values()):
                    dead = [
                        mid
                        for mid, m in g.members.items()
                        if not m.join_waiter and (now - m.last_seen) * 1000 > m.session_ms
                    ]
                    for mid in dead:
                        del g.members[mid]
                    if dead:
                        self._after_change(g)
