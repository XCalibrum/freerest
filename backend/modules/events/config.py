"""Konfiguracja tematu zgodna z semantyką Kafki: wartości domyślne i walidacja zmian."""

from typing import Any

from app.core.errors import ValidationFailed

DEFAULTS: dict[str, Any] = {
    "partitions": 1,
    "replication_factor": 1,
    "retention_ms": 604_800_000,  # 7 dni, jak `log.retention.hours=168`
    "retention_bytes": -1,
    "cleanup_policy": "delete",
    "max_message_bytes": 1_048_588,
    "schema": None,  # JSON Schema payloadu (opcjonalnie)
    "dead_letter": False,  # konsument odrzucający komunikat przekazuje go do `{temat}.DLT`
    "retries": 0,  # liczba tematów `{temat}.retry-{n}` przed DLT
    "retry_delay_ms": 0,
    "state": "ok",  # ok | paused | unavailable (W5 dla kanałów)
    "reject": {"percent": 0, "when": None},  # symulacja błędów konsumpcji
}
CLEANUP = ("delete", "compact", "compact,delete")
STATES = ("ok", "paused", "unavailable")
MAX_BROKERS = 3  # symulowany klaster — replication.factor nie może go przekroczyć


def with_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    out = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
    out["reject"] = {**DEFAULTS["reject"], **(raw.get("reject") or {})}
    return out


def _int(issues: list[str], data: dict[str, Any], key: str, lo: int) -> None:
    try:
        data[key] = int(data[key])
    except (TypeError, ValueError):
        issues.append(f"{key}: oczekiwana liczba całkowita")
        return
    if data[key] < lo:
        issues.append(f"{key}: minimum {lo}")


def merge(current: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Nowa konfiguracja po zmianie; błędy jak w Kafce (InvalidPartitions, InvalidConfig…)."""
    old = with_defaults(current)
    data = with_defaults({**old, **patch})
    issues: list[str] = []
    for key, lo in (
        ("partitions", 1),
        ("replication_factor", 1),
        ("retention_ms", -1),
        ("retention_bytes", -1),
        ("max_message_bytes", 0),
        ("retries", 0),
        ("retry_delay_ms", 0),
    ):
        _int(issues, data, key, lo)
    if not issues:
        if data["partitions"] < old["partitions"]:
            issues.append("partitions: liczbę partycji można tylko zwiększyć")
        if data["replication_factor"] > MAX_BROKERS:
            issues.append(f"replication_factor: klaster ma {MAX_BROKERS} serwery")
        if data["retries"] > 5:
            issues.append("retries: maksymalnie 5 tematów retry")
    if data["cleanup_policy"] not in CLEANUP:
        issues.append(f"cleanup_policy: jedno z {', '.join(CLEANUP)}")
    if data["state"] not in STATES:
        issues.append(f"state: jedno z {', '.join(STATES)}")
    schema = data["schema"]
    if schema is not None and not isinstance(schema, dict):
        issues.append("schema: obiekt JSON Schema albo null")
    reject = data["reject"]
    try:
        reject["percent"] = int(reject.get("percent") or 0)
    except (TypeError, ValueError):
        issues.append("reject.percent: liczba 0..100")
    else:
        if not 0 <= reject["percent"] <= 100:
            issues.append("reject.percent: liczba 0..100")
    data["dead_letter"] = bool(data["dead_letter"])
    if issues:
        raise ValidationFailed(issues)
    return data
