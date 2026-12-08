"""Testy tematyki eventów."""

from httpx import AsyncClient


async def test_utworzenie_tematu_unikat_ogolnie(client: AsyncClient) -> None:
    resp = await client.post("/api/topics", json={"slug": "faktury-temat"})
    assert resp.status_code == 200
    resp = await client.post("/api/topics", json={"slug": "faktury-temat"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "events.slug_taken"


async def test_publikacja_i_odczyt(client: AsyncClient) -> None:
    await client.post("/api/topics", json={"slug": "zamowienia"})
    resp = await client.post(
        "/api/topics/zamowienia/publish", json={"payload": {"zamowienie": "Z-1"}}
    )
    assert resp.status_code == 200
    resp = await client.get("/api/topics/zamowienia/events")
    assert resp.json()[0]["payload"] == {"zamowienie": "Z-1"}


async def test_temat_wskazuje_system(client: AsyncClient) -> None:
    resp = await client.post("/api/systems", json={"name": "Magazyn"})
    assert resp.status_code == 200, resp.text
    resp = await client.post("/api/topics", json={"slug": "palety", "system": "magazyn"})
    assert resp.json()["system"] == "magazyn"
    resp = await client.get("/api/topics", params={"system": "magazyn"})
    assert [t["slug"] for t in resp.json()] == ["palety"]
    resp = await client.get("/api/topics", params={"system": "inny"})
    assert resp.json() == []
