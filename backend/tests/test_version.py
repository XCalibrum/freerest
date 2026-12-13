"""Wersja z liczby commitów i `GET /api/about`."""

import pytest
from httpx import AsyncClient

from app.version import VERSION, entries, version_for


@pytest.mark.parametrize(
    ("commits", "version"),
    [(0, "0.0.1"), (10, "0.0.2"), (90, "0.1.0"), (100, "0.1.1"), (1000, "1.0.1")],
)
def test_version_for_przy_progu(commits: int, version: str) -> None:
    assert version_for(commits) == version


async def test_about_gdy_pytamy_o_wersje(client: AsyncClient) -> None:
    body = (await client.get("/api/about")).json()
    assert body["version"] == VERSION == entries()[0]["version"]
    assert body["history"][0]["pl"] and body["history"][0]["en"]
    assert body["provider"] == "Calibrum"
