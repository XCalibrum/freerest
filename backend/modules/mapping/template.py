"""Szablony ``{{...}}`` w regułach mappingu: ta sama składnia co szablony mocków (D12),
ale nad pełnym kontekstem łącznika (``request.*``, ``response.*``, ``error.*``, ``vars.*``, ``item.*``)."""

import json
import random
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from modules.mapping.paths import MISSING, get_path

_PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z0-9_.\[\]-]+)\s*\}\}")


def _builtin(path: str) -> Any:
    if path == "now":
        return datetime.now(UTC).isoformat()
    if path == "today":
        return datetime.now(UTC).date().isoformat()
    if path == "uuid":
        return uuid.uuid4().hex
    if path == "random":
        return random.randint(0, 999_999)  # noqa: S311 (dane testowe, nie krypto)
    return MISSING


def resolve(path: str, ctx: dict[str, Any]) -> Any:
    value = _builtin(path)
    if value is MISSING:
        value = get_path(ctx, path)
    return value


def _text(value: Any) -> str:
    if value is MISSING or value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def render(tpl: Any, ctx: dict[str, Any]) -> Any:
    """Cały napis ``{{x}}`` zwraca wartość z typem, a tekst z wstawkami zwraca napis."""
    if isinstance(tpl, dict):
        return {k: render(v, ctx) for k, v in tpl.items()}
    if isinstance(tpl, list):
        return [render(v, ctx) for v in tpl]
    if not isinstance(tpl, str):
        return tpl
    whole = _PLACEHOLDER.fullmatch(tpl.strip())
    if whole:
        value = resolve(whole.group(1), ctx)
        return None if value is MISSING else value
    return _PLACEHOLDER.sub(lambda m: _text(resolve(m.group(1), ctx)), tpl)
