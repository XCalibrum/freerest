"""Ścieżki w notacji kropkowej (D35): ``a.b[0].c``, ``items[].price`` (``[]`` = każdy element)."""

import re
from typing import Any

_TOKEN = re.compile(r"([^.\[\]]+)|\[(\d*)\]")


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"

    def __bool__(self) -> bool:
        return False


#: brak wartości pod ścieżką (różny od ``None`` zapisanego w danych)
MISSING: Any = _Missing()
EACH = "[]"


def parse(path: str) -> list[str | int]:
    """``a.items[].x[0]`` → ``['a', 'items', '[]', 'x', 0]``."""
    out: list[str | int] = []
    for name, index in _TOKEN.findall(path.strip()):
        if name:
            out.append(name)
        elif index == "":
            out.append(EACH)
        else:
            out.append(int(index))
    return out


def has_each(path: str) -> bool:
    return "[]" in path


def _get(data: Any, tokens: list[str | int]) -> Any:
    if not tokens:
        return data
    head, rest = tokens[0], tokens[1:]
    if head == EACH:
        if not isinstance(data, list):
            return MISSING
        values = [_get(item, rest) for item in data]
        return [v for v in values if v is not MISSING]
    if isinstance(head, int):
        if isinstance(data, list) and -len(data) <= head < len(data):
            return _get(data[head], rest)
        return MISSING
    if isinstance(data, dict) and head in data:
        return _get(data[head], rest)
    return MISSING


def get_path(data: Any, path: str) -> Any:
    """Wartość pod ścieżką albo ``MISSING``. Z ``[]`` zwraca listę wartości z elementów."""
    return _get(data, parse(path))


def _container_for(token: str | int) -> Any:
    return [] if token == EACH or isinstance(token, int) else {}


def _set(data: Any, tokens: list[str | int], value: Any) -> Any:
    head, rest = tokens[0], tokens[1:]
    if head == EACH:
        values = value if isinstance(value, list) else [value]
        items = data if isinstance(data, list) else []
        while len(items) < len(values):
            items.append(_container_for(rest[0]) if rest else None)
        for i, v in enumerate(values):
            items[i] = _set(items[i], rest, v) if rest else v
        return items
    if isinstance(head, int):
        items = data if isinstance(data, list) else []
        while len(items) <= head:
            items.append(_container_for(rest[0]) if rest else None)
        items[head] = _set(items[head], rest, value) if rest else value
        return items
    obj = data if isinstance(data, dict) else {}
    if rest:
        obj[head] = _set(obj.get(head, _container_for(rest[0])), rest, value)
    else:
        obj[head] = value
    return obj


def set_path(data: dict[str, Any], path: str, value: Any) -> dict[str, Any]:
    """Zapisuje wartość, tworząc brakujące obiekty i tablice. ``a.items[].x`` z listą wartości
    rozkłada je po elementach (element i dostaje wartość i)."""
    tokens = parse(path)
    if not tokens:
        return data
    result = _set(data, tokens, value)
    return result if isinstance(result, dict) else data
