"""Walidacja deklaracji Rabbit zgodna z semantyką brokera (argumenty kolejek, typy exchange)."""

from typing import Any

from app.core.errors import ValidationFailed

EXCHANGE_TYPES = ("direct", "topic", "fanout", "headers")
QUEUE_TYPES = ("classic", "quorum")
OVERFLOW = ("drop-head", "reject-publish", "reject-publish-dlx")
STATES = ("ok", "paused", "unavailable")
INT_ARGS = ("x-message-ttl", "x-max-length", "x-max-priority", "x-delivery-limit")
STR_ARGS = ("x-overflow", "x-dead-letter-exchange", "x-dead-letter-routing-key")


def check_queue(body: dict[str, Any]) -> dict[str, Any]:
    """Normalizuje typ, flagi i argumenty; łamanie zasad RabbitMQ to błąd walidacji."""
    issues: list[str] = []
    qtype = str(body.get("queue_type") or "classic")
    if qtype not in QUEUE_TYPES:
        issues.append(f"queue_type: jedno z {', '.join(QUEUE_TYPES)}")
    args: dict[str, Any] = {}
    for key, value in (body.get("arguments") or {}).items():
        if value in (None, ""):
            continue
        if key in INT_ARGS:
            try:
                args[key] = int(value)
            except (TypeError, ValueError):
                issues.append(f"{key}: liczba całkowita")
                continue
            if args[key] < 0:
                issues.append(f"{key}: wartość nieujemna")
        elif key in STR_ARGS:
            args[key] = str(value)
        else:
            issues.append(f"{key}: argument nieobsługiwany")
    if args.get("x-overflow", "drop-head") not in OVERFLOW:
        issues.append(f"x-overflow: jedno z {', '.join(OVERFLOW)}")
    if "x-max-priority" in args and not 1 <= args["x-max-priority"] <= 255:
        issues.append("x-max-priority: zakres 1..255")
    if qtype == "quorum":
        if body.get("exclusive") or body.get("auto_delete"):
            issues.append("kolejka quorum nie może być exclusive ani auto-delete")
        if body.get("durable") is False:
            issues.append("kolejka quorum musi być durable")
        if "x-max-priority" in args:
            issues.append("x-max-priority: niedostępne dla kolejek quorum")
    elif "x-delivery-limit" in args:
        issues.append("x-delivery-limit: tylko kolejki quorum")
    if issues:
        raise ValidationFailed(issues)
    return {
        "queue_type": qtype,
        "exclusive": bool(body.get("exclusive", False)),
        "auto_delete": bool(body.get("auto_delete", False)),
        "durable": True if qtype == "quorum" else bool(body.get("durable", True)),
        "arguments": args,
    }


def check_config(current: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    data = {**current, **{k: v for k, v in patch.items() if k in ("state", "reject")}}
    if data.get("state", "ok") not in STATES:
        raise ValidationFailed([f"state: jedno z {', '.join(STATES)}"])
    reject = {"percent": 0, "when": None, **(data.get("reject") or {})}
    try:
        reject["percent"] = int(reject.get("percent") or 0)
    except (TypeError, ValueError) as exc:
        raise ValidationFailed(["reject.percent: liczba 0..100"]) from exc
    if not 0 <= reject["percent"] <= 100:
        raise ValidationFailed(["reject.percent: liczba 0..100"])
    data["reject"] = reject
    return data


def check_exchange(body: dict[str, Any]) -> dict[str, Any]:
    typ = str(body.get("type") or "direct")
    if typ not in EXCHANGE_TYPES:
        raise ValidationFailed([f"type: jedno z {', '.join(EXCHANGE_TYPES)}"])
    name = str(body.get("name", "")).strip()
    if not name or name.startswith("amq."):
        raise ValidationFailed(["name: wymagana, prefiks „amq.” zarezerwowany"])
    return {
        "name": name,
        "type": typ,
        "durable": bool(body.get("durable", True)),
        "auto_delete": bool(body.get("auto_delete", False)),
    }
