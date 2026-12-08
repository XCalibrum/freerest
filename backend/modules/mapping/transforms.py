"""Katalog transformacji reguł mappingu: funkcja + opis parametrów (do pokazania w UI)."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from modules.mapping.template import render


class TransformError(ValueError):
    """Transformacja nie dała się wykonać (zły typ wartości, złe parametry)."""


@dataclass
class Transform:
    fn: Callable[[Any, dict[str, Any], dict[str, Any]], Any]
    description: str
    params: dict[str, dict[str, Any]] = field(default_factory=dict)
    output: str = "any"  # typ wyniku (string|number|boolean|array|any) do walidacji celu


def _str(v: Any) -> str:
    return "" if v is None else str(v)


def _to_number(v: Any, _a: dict, _c: dict) -> Any:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int | float):
        return v
    text = str(v).strip().replace(" ", "").replace(",", ".")
    try:
        num = float(text)
    except ValueError as exc:
        raise TransformError(f"„{v}” nie jest liczbą") from exc
    return int(num) if num.is_integer() and "." not in text else num


def _to_bool(v: Any, _a: dict, _c: dict) -> Any:
    if isinstance(v, bool) or v is None:
        return v
    text = str(v).strip().lower()
    if text in ("true", "1", "yes", "tak", "y", "t"):
        return True
    if text in ("false", "0", "no", "nie", "n", "f", ""):
        return False
    raise TransformError(f"„{v}” nie jest wartością logiczną")


_DATE_TOKENS = (
    ("yyyy", "%Y"),
    ("yy", "%y"),
    ("MM", "%m"),
    ("dd", "%d"),
    ("HH", "%H"),
    ("mm", "%M"),
    ("ss", "%S"),
)


def _pattern(fmt: str) -> str:
    out = fmt
    for token, code in _DATE_TOKENS:
        out = out.replace(token, code)
    return out


def _date_format(v: Any, a: dict, _c: dict) -> Any:
    if v in (None, ""):
        return v
    src, dst = str(a.get("from") or "iso"), str(a.get("to") or "iso")
    text = str(v).strip()
    try:
        if src == "iso":
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        else:
            parsed = datetime.strptime(text, _pattern(src))
    except ValueError as exc:
        raise TransformError(f"„{v}” nie pasuje do formatu daty {src}") from exc
    if dst == "iso":
        return (
            parsed.isoformat()
            if (parsed.hour, parsed.minute, parsed.second) != (0, 0, 0)
            else parsed.date().isoformat()
        )
    return parsed.strftime(_pattern(dst))


def _concat(v: Any, a: dict, _c: dict) -> Any:
    sep = _str(a.get("sep", ""))
    items = v if isinstance(v, list) else [v]
    return sep.join(_str(i) for i in items if i is not None and i != "")


def _split(v: Any, a: dict, _c: dict) -> Any:
    if v is None:
        return []
    sep = a.get("sep") or None
    return [part.strip() for part in str(v).split(sep)]


def _default(v: Any, a: dict, _c: dict) -> Any:
    return a.get("value") if v is None or v == "" else v


def _lookup(v: Any, a: dict, _c: dict) -> Any:
    table = a.get("table") or {}
    if not isinstance(table, dict):
        raise TransformError("tabela lookup musi być obiektem")
    key = _str(v)
    if key in table:
        return table[key]
    return a["fallback"] if "fallback" in a else v


def _substring(v: Any, a: dict, _c: dict) -> Any:
    if v is None:
        return v
    start = int(a.get("start") or 0)
    end = a.get("end")
    return _str(v)[start : int(end) if end not in (None, "") else None]


def _round(v: Any, a: dict, c: dict) -> Any:
    num = _to_number(v, a, c)
    if num is None:
        return None
    digits = int(a.get("n") or 0)
    return round(num) if digits == 0 else round(float(num), digits)


def _template(v: Any, a: dict, c: dict) -> Any:
    return render(str(a.get("expr", "{{value}}")), {**c, "value": v})


def _text_op(op: Callable[[str], str]) -> Callable[[Any, dict, dict], Any]:
    return lambda v, _a, _c: None if v is None else op(_str(v))


TRANSFORMS: dict[str, Transform] = {
    "upper": Transform(_text_op(str.upper), "Wielkie litery", output="string"),
    "lower": Transform(_text_op(str.lower), "Małe litery", output="string"),
    "trim": Transform(_text_op(str.strip), "Usuwa spacje z brzegów", output="string"),
    "to_number": Transform(
        _to_number, "Zamienia na liczbę (przecinek dziesiętny też)", output="number"
    ),
    "to_string": Transform(
        lambda v, _a, _c: None if v is None else _str(v), "Zamienia na tekst", output="string"
    ),
    "to_bool": Transform(_to_bool, "Zamienia na wartość logiczną (tak/nie, 1/0)", output="boolean"),
    "date_format": Transform(
        _date_format,
        "Zmienia format daty (yyyy, MM, dd, HH, mm, ss albo iso)",
        {"from": {"type": "string", "required": False}, "to": {"type": "string", "required": True}},
        "string",
    ),
    "concat": Transform(
        _concat,
        "Łączy wartości (lista źródeł) separatorem",
        {"sep": {"type": "string", "required": False}},
        "string",
    ),
    "split": Transform(
        _split,
        "Dzieli tekst separatorem na listę",
        {"sep": {"type": "string", "required": False}},
        "array",
    ),
    "default": Transform(
        _default, "Wartość, gdy źródło jest puste", {"value": {"type": "any", "required": True}}
    ),
    "lookup": Transform(
        _lookup,
        "Słownik wartości: klucz źródła → wartość celu",
        {
            "table": {"type": "object", "required": True},
            "fallback": {"type": "any", "required": False},
        },
    ),
    "substring": Transform(
        _substring,
        "Fragment tekstu od start do end",
        {
            "start": {"type": "integer", "required": True},
            "end": {"type": "integer", "required": False},
        },
        "string",
    ),
    "round": Transform(
        _round, "Zaokrąglenie do n miejsc", {"n": {"type": "integer", "required": False}}, "number"
    ),
    "template": Transform(
        _template,
        "Szablon z {{value}} i referencjami kontekstu",
        {"expr": {"type": "string", "required": True}},
        "any",
    ),
}

_NAME = re.compile(r"^[a-z_]+$")


def catalog() -> list[dict[str, Any]]:
    return [
        {"name": n, "description": t.description, "params": t.params, "output": t.output}
        for n, t in TRANSFORMS.items()
    ]


def apply_transforms(value: Any, steps: list[dict[str, Any]] | None, ctx: dict[str, Any]) -> Any:
    for step in steps or []:
        name = str(step.get("name", ""))
        transform = TRANSFORMS.get(name) if _NAME.match(name) else None
        if transform is None:
            raise TransformError(f"nieznana transformacja „{name}”")
        value = transform.fn(value, dict(step.get("args") or {}), ctx)
    return value
