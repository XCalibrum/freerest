"""Narzędzia wspólne dla symulacji brokerów (Kafka, Rabbit): walidacja JSON Schema,
warunek „pasuje do komunikatu” i deterministyczne „N% komunikatów”."""

import hashlib
from typing import Any

_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


def schema_issues(schema: dict[str, Any], value: Any, path: str = "$") -> list[str]:
    """Podzbiór JSON Schema: type, required, properties, items, enum, minimum/maximum,
    minLength/maxLength, additionalProperties=false. Zwraca listę błędów (pusta = OK)."""
    issues: list[str] = []
    typ = schema.get("type")
    if typ:
        allowed = typ if isinstance(typ, list) else [typ]
        ok = any(
            isinstance(value, _TYPES.get(t, ()))
            and not (t in ("integer", "number") and isinstance(value, bool))
            for t in allowed
        )
        if not ok:
            return [f"{path}: oczekiwany typ {'/'.join(allowed)}"]
    if "enum" in schema and value not in schema["enum"]:
        issues.append(f"{path}: wartość spoza {schema['enum']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            issues.append(f"{path}: minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            issues.append(f"{path}: maksimum {schema['maximum']}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            issues.append(f"{path}: minimalna długość {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            issues.append(f"{path}: maksymalna długość {schema['maxLength']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                issues.append(f"{path}.{key}: pole wymagane")
        for key, sub in props.items():
            if key in value:
                issues.extend(schema_issues(sub, value[key], f"{path}.{key}"))
        if schema.get("additionalProperties") is False:
            issues.extend(f"{path}.{k}: pole nieznane" for k in value if k not in props)
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            issues.extend(schema_issues(schema["items"], item, f"{path}[{i}]"))
    return issues


def _dig(data: Any, path: str) -> Any:
    current = data
    for seg in [s for s in path.split(".") if s]:
        if isinstance(current, dict) and seg in current:
            current = current[seg]
        else:
            return None
    return current


def matches(when: dict[str, Any] | None, message: dict[str, Any]) -> bool:
    """Warunek na komunikacie: `{"field": "payload.kwota", "op": "gt", "value": 100}`.

    Pola: `payload.*`, `headers.*`, `key`, `routing_key`. Operatory: eq, ne, in, present,
    missing, gt, lt, prefix, contains. Brak warunku = pasuje każdy komunikat.
    """
    if not when:
        return True
    actual = _dig(message, str(when.get("field", "")))
    expected = when.get("value")
    op = str(when.get("op", "eq"))
    if op == "present":
        return actual is not None
    if op == "missing":
        return actual is None
    if op == "eq":
        return str(actual) == str(expected)
    if op == "ne":
        return str(actual) != str(expected)
    if op == "in":
        return str(actual) in [str(e) for e in expected or []]
    if op == "prefix":
        return str(actual or "").startswith(str(expected))
    if op == "contains":
        return str(expected) in str(actual or "")
    try:
        a, e = float(actual), float(expected)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return a > e if op == "gt" else a < e if op == "lt" else False


def picked(percent: int, token: str) -> bool:
    """Deterministyczne „N% komunikatów”: ten sam komunikat zawsze daje ten sam wynik."""
    if percent <= 0:
        return False
    if percent >= 100:
        return True
    digest = hashlib.sha256(token.encode()).digest()
    return int.from_bytes(digest[:2], "big") % 100 < percent


def should_reject(rule: dict[str, Any] | None, message: dict[str, Any], token: str) -> bool:
    """Symulowany konsument odrzuca komunikat: pasuje warunek ORAZ wypadł w N% (100% gdy tylko warunek)."""
    rule = rule or {}
    percent = int(rule.get("percent") or 0)
    when = rule.get("when")
    if not when and percent <= 0:
        return False
    if when and not matches(when, message):
        return False
    return picked(percent if percent > 0 else 100, token)
