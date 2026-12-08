"""Log żądań protokołu Kafki do strumienia na żywo: kto, które API, czego dotyczyło i jakie błędy wróciły."""

import logging
from typing import Any

from app.core.brokerlog import KAFKA, note
from modules.kafka_wire.common import REBALANCE_IN_PROGRESS, Conn

#: API ważne dla człowieka (INFO): JoinGroup, LeaveGroup, SyncGroup, CreateTopics, DeleteTopics,
#: InitProducerId; reszta to rutyna klienta (DEBUG)
NOTABLE = {11, 13, 14, 19, 20, 22}

ERRORS = {
    1: "OFFSET_OUT_OF_RANGE",
    2: "CORRUPT_MESSAGE",
    3: "UNKNOWN_TOPIC_OR_PARTITION",
    5: "LEADER_NOT_AVAILABLE",
    10: "MESSAGE_TOO_LARGE",
    15: "COORDINATOR_NOT_AVAILABLE",
    16: "NOT_COORDINATOR",
    17: "INVALID_TOPIC_EXCEPTION",
    22: "ILLEGAL_GENERATION",
    23: "INCONSISTENT_GROUP_PROTOCOL",
    25: "UNKNOWN_MEMBER_ID",
    27: "REBALANCE_IN_PROGRESS",
    36: "TOPIC_ALREADY_EXISTS",
    37: "INVALID_PARTITIONS",
    76: "UNSUPPORTED_COMPRESSION_TYPE",
    87: "INVALID_RECORD",
    -1: "UNKNOWN_SERVER_ERROR",
}


def error_codes(body: Any) -> list[int]:
    """Niezerowe `error_code` z całej odpowiedzi (bez powtórzeń, w kolejności wystąpienia)."""
    found: list[int] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            code = node.get("error_code")
            if isinstance(code, int) and code and code not in found:
                found.append(code)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(body)
    return found


def topics_of(req: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for key in ("topics", "topic_data"):
        for item in req.get(key) or []:
            if isinstance(item, dict):
                name = item.get("name") or item.get("topic")
                if name and str(name) not in names:
                    names.append(str(name))
    return names


def describe(api_key: int, name: str, req: dict[str, Any], body: dict[str, Any]) -> str:
    parts = [name]
    if req.get("group_id"):
        parts.append(f"grupa {req['group_id']}")
    topics = topics_of(req)
    if topics:
        parts.append(", ".join(topics[:5]) + (f" (+{len(topics) - 5})" if len(topics) > 5 else ""))
    if api_key == 11 and body.get("generation_id", -1) >= 0:  # JoinGroup
        role = (
            "lider"
            if body.get("leader") and body.get("leader") == body.get("member_id")
            else "członek"
        )
        parts.append(f"generacja {body['generation_id']}, {role}")
    if api_key == 22 and body.get("producer_id") is not None:
        parts.append(f"producer_id {body['producer_id']}")
    return " · ".join(parts)


def request(
    api_key: int, name: str, version: int, req: dict[str, Any], body: Any, conn: Conn
) -> None:
    body = body if isinstance(body, dict) else {}
    errors = error_codes(body)
    if errors and set(errors) != {REBALANCE_IN_PROGRESS}:
        level = logging.WARNING
    elif api_key in NOTABLE or errors:
        level = logging.INFO
    else:
        level = logging.DEBUG
    if not KAFKA.isEnabledFor(level):
        return
    message = describe(api_key, name, req, body)
    if errors:
        message += " → " + ", ".join(ERRORS.get(c, str(c)) for c in errors)
    topics = topics_of(req)
    note(
        KAFKA,
        level,
        message,
        client=conn.source,
        channel=topics[0] if len(topics) == 1 else "",
        api=name,
        version=version,
        group=req.get("group_id") or None,
        errors=[ERRORS.get(c, str(c)) for c in errors] or None,
    )
