"""Nazwy narzędzi MCP: tylko `[a-zA-Z0-9_-]`, najwyżej 64 znaki, stabilne między wywołaniami."""

import hashlib
import re
import unicodedata
from collections import Counter

MAX_NAME = 64
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")


def clean(*parts: str) -> str:
    """Sklejone części bez znaków spoza zestawu. Polskie litery tracą ogonki."""
    text = "_".join(p for p in parts if p).replace("ł", "l").replace("Ł", "L")
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"_{2,}", "_", _UNSAFE.sub("_", ascii_text)).strip("_") or "tool"


def _suffixed(name: str, source: str) -> str:
    digest = hashlib.sha256(source.encode()).hexdigest()[:6]
    return f"{name[: MAX_NAME - 7]}_{digest}"


def unique_names(candidates: list[tuple[str, str]]) -> list[str]:
    """`(propozycja, źródło)` → nazwy. Za długa albo powtórzona dostaje skrót ze źródła, więc wynik
    nie zależy od kolejności definicji."""
    seen = Counter(name for name, _ in candidates)
    return [
        _suffixed(name, source) if len(name) > MAX_NAME or seen[name] > 1 else name
        for name, source in candidates
    ]
