"""Interpreter reguł: dopasowanie ścieżki, delay, predykaty i szablony wartości."""

import random
import re
import uuid as uuidlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from modules.objects import ObjectDef, ObjectRecord

_UNIT_MS = {"": 1.0, "ms": 1.0, "s": 1000.0, "min": 60_000.0}
_DELAY = re.compile(r"(\d+(?:\.\d+)?)(ms|s|min)?(?:-(\d+(?:\.\d+)?)(ms|s|min)?)?")
_PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")


@dataclass
class Ctx:
    """Wartości z żądania i ewentualny rekord wynikowy."""

    values: dict[str, Any] = field(default_factory=dict)
    record: dict[str, Any] | None = None
    counter: int = 0
    # wewnętrzne id rekordu z zachowania i jego identyfikator widoczny w odpowiedzi
    # (wartość `id_field` albo samo id) — `{{record.id}}` zawsze go zwraca
    rec_id: str | None = None
    ident: Any = None
    # zmiany rekordów z zachowania — z nich powstają zdarzenia agregatów
    changes: list[Any] = field(default_factory=list)


def match_path(template: str, concrete: str) -> dict[str, str] | None:
    """'/customers/{id}' vs '/customers/42' → {'id': '42'} albo None.

    Kończący parametr chłonie także dalsze segmenty: '/customers/{id}' vs
    '/customers/80-100/Kowalski' → {'id': '80-100/Kowalski'} — złożony identyfikator
    z wartości kilku pól, które `find_record` dopasowuje w kolejności."""
    t_segs = [s for s in template.split("/") if s != ""]
    c_segs = [s for s in concrete.split("/") if s != ""]
    if len(t_segs) != len(c_segs):
        if not (
            len(c_segs) > len(t_segs) >= 2
            and t_segs[-1].startswith("{")
            and t_segs[-1].endswith("}")
        ):
            return None
    else:
        params: dict[str, str] = {}
        for t_seg, c_seg in zip(t_segs, c_segs, strict=True):
            if t_seg.startswith("{") and t_seg.endswith("}"):
                params[t_seg[1:-1]] = c_seg
            elif t_seg != c_seg:
                return None
        return params
    params = {}
    for t_seg, c_seg in zip(t_segs[:-1], c_segs, strict=False):
        if t_seg.startswith("{") and t_seg.endswith("}"):
            params[t_seg[1:-1]] = c_seg
        elif t_seg != c_seg:
            return None
    params[t_segs[-1][1:-1]] = "/".join(c_segs[len(t_segs) - 1 :])
    return params


def parse_delay_seconds(spec: str) -> float:
    """'' albo zapis nie do przeczytania → 0, '200' → 0.2 s, '100-300' → losowo z zakresu.

    Liczba bez jednostki to milisekundy; przyjmujemy też `ms`, `s` i `min` (`2s`, `1.5 s`, `1-3s`,
    `500ms-2s`) oraz przecinek dziesiętny. Zapis z pola w edytorze jest tym, co wpisał człowiek:
    nie może wywracać mocka.
    """
    spec = (spec or "").strip().lower().replace(",", ".").replace(" ", "")
    if not spec:
        return 0.0
    match = _DELAY.fullmatch(spec)
    if match is None:
        return 0.0
    lo_n, lo_u, hi_n, hi_u = match.groups()
    # jednostka zapisana tylko na końcu zakresu („1-3s”) dotyczy obu liczb
    unit_hi = hi_u or ""
    lo = float(lo_n) * _UNIT_MS[lo_u or unit_hi]
    if hi_n is None:
        return lo / 1000.0
    hi = float(hi_n) * _UNIT_MS[unit_hi]
    return random.uniform(min(lo, hi), max(lo, hi)) / 1000.0  # noqa: S311 (delay mocka, nie krypto)


def _dig(data: Any, segments: list[str]) -> Any:
    current = data
    for seg in segments:
        if isinstance(current, dict) and seg in current:
            current = current[seg]
        else:
            return None
    return current


def _lookup(expr: dict, ctx: Ctx) -> Any:
    src = expr.get("src", "body")
    if src == "record":
        return _dig(ctx.record, str(expr.get("field", "")).split("."))
    return _dig(ctx.values.get(src, {}), str(expr.get("field", "")).split("."))


def render_template(tpl: Any, ctx: Ctx) -> Any:
    """Podstawia {{request.*}}, {{record.*}}, {{now}}, {{uuid}}, {{seq}}, {{random}} w JSON."""
    if isinstance(tpl, dict):
        return {k: render_template(v, ctx) for k, v in tpl.items()}
    if isinstance(tpl, list):
        return [render_template(v, ctx) for v in tpl]
    if not isinstance(tpl, str):
        return tpl
    match = _PLACEHOLDER.fullmatch(tpl)
    if match:
        return _resolve_path(match.group(1), ctx)

    def sub(m: re.Match) -> str:
        value = _resolve_path(m.group(1), ctx)
        return value if isinstance(value, str) else jsonish(value)

    return _PLACEHOLDER.sub(sub, tpl)


def jsonish(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def _resolve_path(path: str, ctx: Ctx) -> Any:
    segments = path.split(".")
    head = segments[0]
    if head == "now":
        return datetime.now(UTC).isoformat()
    if head == "uuid":
        return uuidlib.uuid4().hex
    if head == "seq":
        return ctx.counter
    if head == "random":
        return random.randint(0, 999_999)  # noqa: S311 (dane testowe, nie krypto)
    if head == "request":
        return _lookup({"src": segments[1], "field": ".".join(segments[2:])}, ctx)
    if head == "record":
        if segments[1:] == ["id"] and ctx.ident is not None and not (ctx.record or {}).get("id"):
            return ctx.ident
        return _dig(ctx.record, segments[1:])
    if head == "error":
        return _dig(ctx.values.get("error"), segments[1:])
    return None


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _norm_eq(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return value
    return value


def _apply_op(op: str, actual: Any, expected: Any) -> bool:
    if op == "missing":
        return actual is None
    if op == "present":
        return actual is not None
    if op == "eq":
        return _norm_eq(actual) == _norm_eq(expected)
    if op == "ne":
        return _norm_eq(actual) != _norm_eq(expected)
    if op == "in":
        return any(_norm_eq(actual) == _norm_eq(e) for e in expected or [])
    if op == "not_in":
        return not any(_norm_eq(actual) == _norm_eq(e) for e in expected or [])
    if op == "suffix":
        return str(actual or "").endswith(str(expected))
    if op == "prefix":
        return str(actual or "").startswith(str(expected))
    if op == "gt":
        return _num(actual) > _num(expected)
    if op == "gte":
        return _num(actual) >= _num(expected)
    if op == "lt":
        return _num(actual) < _num(expected)
    if op == "lte":
        return _num(actual) <= _num(expected)
    raise ValueError(f"nieznany operator: {op}")


async def eval_pred(pred: dict, ctx: Ctx, session: Any) -> bool:
    """Drzewo warunków: all/any/not albo liść nad źródłem wartości."""
    if "all" in pred:
        return all([await eval_pred(p, ctx, session) for p in pred["all"]])
    if "any" in pred:
        return any([await eval_pred(p, ctx, session) for p in pred["any"]])
    if "not" in pred:
        return not await eval_pred(pred["not"], ctx, session)
    src = pred.get("src", "body")
    if src == "counter":
        return ctx.counter % int(pred.get("n", 1)) == 0
    actual = _lookup({"src": src, "field": pred.get("field", "")}, ctx)
    if src == "store":
        rec_data = await _store_lookup(
            session, str(pred.get("object", "")), _lookup(pred["lookup_from"], ctx)
        )
        actual = _dig(rec_data, str(pred.get("field", "")).split(".")) if rec_data else None
    if src == "store_sum":
        actual = await _store_sum(session, pred, ctx)
    return _apply_op(pred["op"], actual, pred.get("value"))


async def _store_lookup(session: Any, object_key: str, record_id: Any) -> dict | None:
    obj = await session.scalar(select(ObjectDef).where(ObjectDef.key == object_key))
    if obj is None or record_id is None:
        return None
    rec = await session.get(ObjectRecord, str(record_id))
    if rec is None or rec.deleted_at is not None:
        return None
    return rec.data_json


async def _store_sum(session: Any, pred: dict, ctx: Ctx) -> float:
    obj = await session.scalar(
        select(ObjectDef).where(ObjectDef.key == str(pred.get("object", "")))
    )
    if obj is None:
        return 0.0
    filter_field = str(pred.get("filter_field", ""))
    wanted = (
        _lookup(pred["filter_from"], ctx) if "filter_from" in pred else pred.get("filter_value")
    )
    total = 0.0
    rows = await session.scalars(select(ObjectRecord).where(ObjectRecord.object_id == obj.id))
    for rec in rows:
        if rec.deleted_at is not None:
            continue
        if filter_field and str(rec.data_json.get(filter_field, "")) != str(wanted or ""):
            continue
        total += _num(rec.data_json.get(pred.get("field", "")))
    if "add_from" in pred:
        total += _num(_lookup(pred["add_from"], ctx))
    return total
