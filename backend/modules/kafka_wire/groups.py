"""API grup konsumentów i administracji: koordynator w pamięci, zatwierdzone offsety w `events`
(`ConsumerOffset` — te same, które UI pokazuje jako grupy z lagiem i które resetuje)."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.core.errors import DomainError
from modules.events import ConsumerOffset, configure_topic, create_topic, delete_topic, get_topic
from modules.kafka_wire.common import (
    INVALID_PARTITIONS,
    INVALID_TOPIC,
    NONE,
    TOPIC_ALREADY_EXISTS,
    UNKNOWN_MEMBER_ID,
    UNKNOWN_OPS,
    UNKNOWN_TOPIC,
    Conn,
)


async def find_coordinator(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    me = {"node_id": 0, "host": conn.host, "port": conn.port, "error_code": NONE}
    keys = req.get("coordinator_keys") or [req.get("key", "")]
    return {**me, "coordinators": [{**me, "key": k} for k in keys]}


async def join_group(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    out = await conn.coordinator.join(req, conn.client_id, conn.peer)
    return {"protocol_name": "", "leader": "", "members": [], **out}


async def sync_group(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    return await conn.coordinator.sync(req)


async def heartbeat(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    return {"error_code": conn.coordinator.heartbeat(req)}


async def leave_group(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    members = req.get("members")
    ids = [m["member_id"] for m in members] if members is not None else [req.get("member_id", "")]
    codes = conn.coordinator.leave(req["group_id"], ids)
    return {
        "error_code": NONE if members is not None else codes[0],
        "members": [{"member_id": i, "error_code": c} for i, c in zip(ids, codes, strict=True)],
    }


async def _offset_row(session: Any, topic: str, group: str, partition: int) -> ConsumerOffset:
    row = await session.scalar(
        select(ConsumerOffset).where(
            ConsumerOffset.topic_slug == topic,
            ConsumerOffset.group_id == group,
            ConsumerOffset.partition == partition,
        )
    )
    if row is None:
        row = ConsumerOffset(
            topic_slug=topic, group_id=group, partition=partition, owner_id="system"
        )
        session.add(row)
    return row


async def offset_commit(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    group, generation = req["group_id"], req.get("generation_id", -1)
    err = NONE
    if generation >= 0:  # commit członka grupy; generation -1 = commit bez grupy (assign)
        g = conn.coordinator.groups.get(group)
        if g is None or req.get("member_id") not in g.members:
            err = UNKNOWN_MEMBER_ID
        else:
            err = conn.coordinator.heartbeat({**req, "generation_id": generation})
    topics = []
    now = datetime.now(UTC)
    for t in req["topics"] or []:
        topic = await get_topic(session, t["name"], required=False)
        parts = []
        for p in t["partitions"] or []:
            idx = p["partition_index"]
            code = err
            if topic is None or not 0 <= idx < topic.config["partitions"]:
                code = UNKNOWN_TOPIC
            if code == NONE:
                row = await _offset_row(session, t["name"], group, idx)
                row.committed = int(p["committed_offset"])
                row.client, row.last_seen = conn.source, now
            parts.append({"partition_index": idx, "error_code": code})
        topics.append({"name": t["name"], "partitions": parts})
    await session.commit()
    return {"topics": topics}


async def offset_fetch(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    rows = list(
        await session.scalars(
            select(ConsumerOffset).where(ConsumerOffset.group_id == req["group_id"])
        )
    )
    committed = {(r.topic_slug, r.partition): r.committed for r in rows}
    wanted = req.get("topics")
    if wanted is None:  # wszystkie tematy grupy
        names = sorted({r.topic_slug for r in rows})
        wanted = [
            {"name": n, "partition_indexes": sorted(p for t, p in committed if t == n)}
            for n in names
        ]
    topics = [
        {
            "name": t["name"],
            "partitions": [
                {
                    "partition_index": i,
                    "committed_offset": committed.get((t["name"], i), -1),
                    "committed_leader_epoch": -1,
                    "metadata": "",
                    "error_code": NONE,
                }
                for i in t["partition_indexes"] or []
            ],
        }
        for t in wanted
    ]
    return {"topics": topics, "error_code": NONE}


async def _known_groups(session: Any, conn: Conn) -> set[str]:
    stored = set(await session.scalars(select(ConsumerOffset.group_id).distinct()))
    return stored | set(conn.coordinator.groups)


async def list_groups(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    groups = []
    for gid in sorted(await _known_groups(session, conn)):
        g = conn.coordinator.groups.get(gid)
        state = g.state if g else "Empty"
        if req.get("states_filter") and state not in req["states_filter"]:
            continue
        kind = (g.protocol_type if g else "") or "consumer"
        groups.append({"group_id": gid, "protocol_type": kind, "group_state": state})
    return {"error_code": NONE, "groups": groups}


async def describe_groups(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    known = await _known_groups(session, conn)
    out = []
    for gid in req["groups"] or []:
        g = conn.coordinator.groups.get(gid)
        members = [
            {
                "member_id": m.member_id,
                "client_id": m.client_id,
                "client_host": m.host,
                "member_metadata": dict(m.protocols).get(g.protocol, b""),
                "member_assignment": m.assignment,
            }
            for m in (g.members.values() if g else [])
        ]
        state = (g.state if g else "Empty") if gid in known else "Dead"
        out.append(
            {
                "error_code": NONE,
                "group_id": gid,
                "group_state": state,
                "protocol_type": (g.protocol_type if g else "") or "consumer",
                "protocol_data": g.protocol if g else "",
                "members": members,
                "authorized_operations": UNKNOWN_OPS,
            }
        )
    return {"groups": out}


async def create_topics(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    """Tematy tworzone klientem (AdminClient, KafkaAdmin): bez systemu, widoczne w UI do przypięcia."""
    out = []
    for t in req["topics"] or []:
        name, parts = t["name"], t["num_partitions"]
        res = {"name": name, "num_partitions": parts, "replication_factor": 1, "error_code": NONE}
        if parts == 0 or parts < -1:
            out.append(
                {**res, "error_code": INVALID_PARTITIONS, "error_message": "num_partitions > 0"}
            )
            continue
        if await get_topic(session, name, required=False) is not None:
            msg = f"Temat „{name}” już istnieje."
            out.append({**res, "error_code": TOPIC_ALREADY_EXISTS, "error_message": msg})
            continue
        if req.get("validate_only"):
            out.append(res)
            continue
        try:
            await create_topic(session, "system", name, name=name)
            if parts > 1:
                await configure_topic(session, name, {"partitions": parts})
        except DomainError as exc:
            await session.rollback()
            out.append({**res, "error_code": INVALID_TOPIC, "error_message": exc.message})
            continue
        out.append({**res, "num_partitions": max(parts, 1)})
    return {"topics": out}


async def delete_topics(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    """Tematy usuwane klientem (AdminClient): znikają z UI razem z logiem i offsetami."""
    names = list(req.get("topic_names") or []) + [
        t["name"] for t in req.get("topics") or [] if t.get("name")
    ]
    out = []
    for name in names:
        res = {"name": name, "error_code": NONE, "error_message": None}
        if await get_topic(session, name, required=False) is None:
            msg = f"Temat „{name}” nie istnieje."
            out.append({**res, "error_code": UNKNOWN_TOPIC, "error_message": msg})
            continue
        try:
            await delete_topic(session, name, force=True)
        except DomainError as exc:
            await session.rollback()
            out.append({**res, "error_code": INVALID_TOPIC, "error_message": exc.message})
            continue
        out.append(res)
    return {"responses": out}


GROUP_HANDLERS = {
    8: offset_commit,
    9: offset_fetch,
    10: find_coordinator,
    11: join_group,
    12: heartbeat,
    13: leave_group,
    14: sync_group,
    15: describe_groups,
    16: list_groups,
    19: create_topics,
    20: delete_topics,
}
