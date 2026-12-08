"""Testy audytu: zapis przez serwis, odczyt przez API."""

from httpx import AsyncClient


async def test_logowanie_i_odczyt_przez_api(client: AsyncClient) -> None:
    resp = await client.get("/api/audit")
    assert resp.status_code == 200
    assert resp.json() == []

    from app.core.db import holder

    async with holder.sessionmaker() as session:
        from modules.audit import log_action

        await log_action(session, "object.create", {"key": "demo"})

    resp = await client.get("/api/audit")
    assert resp.status_code == 200
    entries = resp.json()
    assert len(entries) == 1
    assert entries[0]["action"] == "object.create"
    assert entries[0]["details"] == {"key": "demo"}
