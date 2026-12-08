"""Maskowanie danych wrażliwych przed zapisem do logów i audytu."""

from typing import Any


def mask(value: Any) -> str:
    """Zostawia ostatnie 4 znaki, resztę zastępuje gwiazdkami."""
    text = str(value)
    if len(text) <= 4:
        return "****"
    return "*" * (len(text) - 4) + text[-4:]


def redact(data: Any, masked_keys: set[str]) -> Any:
    """Rekurencyjnie maskuje wartości pól z listy zamaskowanych kluczy."""
    if isinstance(data, dict):
        return {
            key: (mask(value) if key in masked_keys else redact(value, masked_keys))
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [redact(item, masked_keys) for item in data]
    return data
