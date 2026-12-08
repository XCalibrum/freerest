"""Wykonanie reguł mappingu (D35).

Reguła: ``{"target": "customer.firstName", "source": "request.body.FirstName"}`` albo ``"const"``,
albo ``"template"``. ``"source"`` może być listą ścieżek (wartość = lista, np. do ``concat``).
``"transform": [{"name": ..., "args": {...}}]``. Pętla po tablicy:
``{"foreach": {"source": "request.body.Items", "target": "lines", "rules": [...]}}``; wewnątrz
pętli źródło to ``item.*`` (oraz ``index``), a cele są względne wobec elementu.
Brak wartości źródła i brak transformacji ``default`` = pole pominięte.
"""

from typing import Any

from modules.mapping.paths import MISSING, get_path, has_each, set_path
from modules.mapping.template import render
from modules.mapping.transforms import TransformError, apply_transforms


class MappingError(ValueError):
    """Reguła nie dała się wykonać: ``target`` i powód (do ``issues``)."""

    def __init__(self, target: str, reason: str) -> None:
        super().__init__(f"{target}: {reason}")
        self.target = target
        self.reason = reason


def _has_default(rule: dict[str, Any]) -> bool:
    return any(step.get("name") == "default" for step in rule.get("transform") or [])


def _source_value(rule: dict[str, Any], ctx: dict[str, Any]) -> Any:
    if "const" in rule:
        return rule["const"]
    if "template" in rule:
        return render(rule["template"], ctx)
    source = rule.get("source")
    if isinstance(source, list):
        values = [get_path(ctx, str(s)) for s in source]
        return (
            MISSING
            if all(v is MISSING for v in values)
            else [None if v is MISSING else v for v in values]
        )
    if isinstance(source, str) and source:
        return get_path(ctx, source)
    return MISSING


def _apply_rule(out: dict[str, Any], rule: dict[str, Any], ctx: dict[str, Any]) -> None:
    target = str(rule.get("target") or "")
    if not target:
        raise MappingError("?", "reguła bez pola celu")
    value = _source_value(rule, ctx)
    if value is MISSING:
        if not _has_default(rule):
            return
        value = None
    steps = rule.get("transform") or []
    elementwise = (
        isinstance(rule.get("source"), str) and has_each(rule["source"]) and has_each(target)
    )
    try:
        if elementwise and isinstance(value, list):
            value = [apply_transforms(v, steps, ctx) for v in value]
        else:
            value = apply_transforms(value, steps, ctx)
    except TransformError as exc:
        raise MappingError(target, str(exc)) from exc
    set_path(out, target, value)


def _apply_foreach(out: dict[str, Any], spec: dict[str, Any], ctx: dict[str, Any]) -> None:
    target = str(spec.get("target") or "")
    if not target:
        raise MappingError("?", "pętla bez pola celu")
    items = get_path(ctx, str(spec.get("source") or ""))
    if items is MISSING:
        return
    if not isinstance(items, list):
        raise MappingError(target, "źródło pętli nie jest tablicą")
    result = [
        apply_mapping(spec.get("rules") or [], {**ctx, "item": item, "index": i})
        for i, item in enumerate(items)
    ]
    set_path(out, target, result)


def apply_mapping(rules: list[dict[str, Any]], ctx: dict[str, Any]) -> dict[str, Any]:
    """Wynik mappingu jako nowy obiekt JSON. Błąd reguły → ``MappingError``."""
    out: dict[str, Any] = {}
    for rule in rules or []:
        if "foreach" in rule:
            _apply_foreach(out, dict(rule["foreach"] or {}), ctx)
        else:
            _apply_rule(out, rule, ctx)
    return out
