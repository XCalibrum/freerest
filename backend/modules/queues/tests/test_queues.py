"""Testy kolejek: definicje, ręczne wysłanie wiadomości i log."""

from httpx import AsyncClient

import modules.queues as queues_mod
from modules.queues.ports import MemoryQueuePublisher


async def test_utworzenie_kolejki_unikat_globalnie(client: AsyncClient) -> None:
    resp = await client.post("/api/queues", json={"slug": "faktury-kolejka", "name": "Faktury"})
    assert resp.status_code == 200
    assert resp.json()["routing_key"] == "faktury-kolejka"
    resp = await client.post("/api/queues", json={"slug": "faktury-kolejka"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "queues.slug_taken"


async def test_wysylka_i_odczyt_logu(client: AsyncClient) -> None:
    fake = MemoryQueuePublisher()
    queues_mod.set_publisher(fake)
    try:
        await client.post("/api/queues", json={"slug": "zamowienia-kolejka"})
        resp = await client.post(
            "/api/queues/zamowienia-kolejka/messages", json={"payload": {"zamowienie": "Z-1"}}
        )
        assert resp.status_code == 200
        resp = await client.get("/api/queues/zamowienia-kolejka/messages")
        assert resp.json()[0]["payload"] == {"zamowienie": "Z-1"}
        # wiadomość poszła też do brokera (tu atrapa)
        assert fake.sent[-1][0].name == "zamowienia-kolejka"
        assert fake.sent[-1][1] == {"zamowienie": "Z-1"}
    finally:
        queues_mod.set_publisher(MemoryQueuePublisher())


async def test_brak_kolejki(client: AsyncClient) -> None:
    resp = await client.post("/api/queues/brak/messages", json={"payload": {}})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "queues.not_found"


async def test_kolejka_wskazuje_system(client: AsyncClient) -> None:
    resp = await client.post("/api/systems", json={"name": "Magazyn"})
    assert resp.status_code == 200, resp.text
    resp = await client.post("/api/queues", json={"slug": "palety-kolejka", "system": "magazyn"})
    assert resp.json()["system"] == "magazyn"
    resp = await client.get("/api/queues", params={"system": "magazyn"})
    assert [q["slug"] for q in resp.json()] == ["palety-kolejka"]
    resp = await client.get("/api/queues", params={"system": "inny"})
    assert resp.json() == []
