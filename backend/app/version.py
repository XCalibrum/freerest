"""Wersja aplikacji liczona z liczby commitów (``versions.json``).

Numeracja zaczyna się od 0.0.1. Co 10 commitów rośnie trzecia liczba, co 100 druga, co 1000 pierwsza
(commit 0 daje 0.0.1, 10 daje 0.0.2, 100 daje 0.1.1, 1000 daje 1.0.1). Każdy próg ma wpis w historii z opisem
po polsku i angielsku. Wpisy dodaje ``node scripts/version.mjs stamp`` (zasada: AGENT-COMMON, sekcja Wersja).
"""

import json
from pathlib import Path
from typing import Any

STEP = 10
_FILE = Path(__file__).with_name("versions.json")


def version_for(commits: int) -> str:
    """Wersja dla progu (liczba commitów podzielna przez 10)."""
    n = commits + STEP
    return f"{n // 1000}.{n % 1000 // 100}.{n % 100 // STEP}"


def entries() -> list[dict[str, Any]]:
    """Historia od najnowszej, każdy wpis z wyliczoną wersją."""
    data = json.loads(_FILE.read_text(encoding="utf-8"))
    rows = [{**e, "version": version_for(int(e["commits"]))} for e in data["history"]]
    return sorted(rows, key=lambda e: e["commits"], reverse=True)


VERSION: str = entries()[0]["version"]
