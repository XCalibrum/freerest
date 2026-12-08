"""Wartość komunikatu brokera (bajty Kafki/AMQP) ↔ payload w logu freerest (JSON widoczny w UI i HTTP API).

- poprawny JSON w UTF-8 → zapisany jako JSON (UI pokazuje go wprost); odczyt oddaje zwięzły JSON
  (te same dane, bez oryginalnych spacji),
- inny tekst UTF-8 → `{"$text": "…"}`, odczyt oddaje dokładnie ten tekst,
- dane binarne → `{"$base64": "…"}`, odczyt oddaje dokładnie te bajty,
- brak wartości (tombstone) → `null`.
"""

import base64
import json
from typing import Any


def to_payload(value: bytes | None) -> Any:
    if value is None:
        return None
    try:
        text = value.decode("utf-8")
    except UnicodeDecodeError:
        return {"$base64": base64.b64encode(value).decode("ascii")}
    try:
        return json.loads(text)
    except ValueError:
        return {"$text": text}


def from_payload(payload: Any) -> bytes | None:
    if payload is None:
        return None
    if isinstance(payload, dict) and len(payload) == 1:
        if isinstance(payload.get("$text"), str):
            return payload["$text"].encode("utf-8")
        if isinstance(payload.get("$base64"), str):
            return base64.b64decode(payload["$base64"])
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def text(value: bytes | None) -> str | None:
    """Klucz i wartości nagłówków: w logu jako tekst."""
    return None if value is None else value.decode("utf-8", "replace")
