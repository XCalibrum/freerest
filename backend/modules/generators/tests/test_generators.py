"""W4: generator eventów i komunikatów — scenariusze, źródła danych, postęp i stop."""

import asyncio

from httpx import AsyncClient


async def _setup(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post("/api/topics", json={"slug": "zamowienia", "system": "sklep"})
    await client.post("/api/queues", json={"slug": "wysylki", "system": "sklep"})


async def _events(client: AsyncClient, slug: str = "zamowienia") -> list[dict]:
    return (await client.get(f"/api/topics/{slug}/events")).json()


async def test_pojedynczy_z_szablonem_i_bindowaniem(client: AsyncClient) -> None:
    await _setup(client)
    resp = await client.post(
        "/api/generators?wait=true",
        json={
            "target": "zamowienia",
            "scenario": "single",
            "template": {"nr": "ZAM-{{seq}}", "id": "{{uuid}}", "kiedy": "{{now}}"},
        },
    )
    assert resp.status_code == 200, resp.text
    run = resp.json()
    assert run["status"] == "done" and run["sent"] == 1 and run["progress"] == 1
    [event] = await _events(client)
    assert event["payload"]["nr"] == "ZAM-1"
    assert len(event["payload"]["id"]) == 32
    assert event["source"].startswith("generator:")


async def test_seria_z_rekordow_obiektu_na_kolejke(client: AsyncClient) -> None:
    await _setup(client)
    await client.post("/api/objects", json={"key": "towar", "fields": [{"key": "n"}]})
    for name in ("A", "B"):
        await client.post("/api/objects/towar/records", json={"n": name})
    resp = await client.post(
        "/api/generators?wait=true",
        json={
            "target_kind": "queue",
            "target": "wysylki",
            "scenario": "series",
            "count": 5,
            "source": "records",
            "object": "towar",
            "template": {"towar": "{{record.n}}", "nr": "{{seq}}"},
        },
    )
    assert resp.json()["sent"] == 5, resp.text
    msgs = (await client.get("/api/queues/wysylki/messages")).json()
    assert sorted(m["payload"]["towar"] for m in msgs) == ["A", "A", "A", "B", "B"]


async def test_burst_wysyla_paczki(client: AsyncClient) -> None:
    await _setup(client)
    resp = await client.post(
        "/api/generators?wait=true",
        json={"target": "zamowienia", "scenario": "burst", "count": 7, "burst_size": 3},
    )
    assert resp.json()["sent"] == 7
    assert len(await _events(client)) == 7


async def test_strumien_da_sie_zatrzymac_i_widac_postep(client: AsyncClient) -> None:
    await _setup(client)
    run = (
        await client.post(
            "/api/generators",
            json={"target": "zamowienia", "scenario": "stream", "count": 0, "interval_ms": 10},
        )
    ).json()
    assert run["status"] == "running" and run["total"] is None
    # bez odpytywania w trakcie: w testach wszystkie sesje dzielą jedno połączenie SQLite
    await asyncio.sleep(0.15)
    stopped = (await client.post(f"/api/generators/{run['id']}/stop")).json()
    assert stopped["status"] == "stopped" and stopped["sent"] >= 2
    sent = stopped["sent"]
    await asyncio.sleep(0.05)
    assert len(await _events(client)) == sent
    runs = (await client.get("/api/generators?target=zamowienia")).json()
    assert runs[0]["id"] == run["id"]


async def test_walidacja(client: AsyncClient) -> None:
    await _setup(client)
    resp = await client.post("/api/generators", json={"target": "zamowienia", "scenario": "x"})
    assert resp.status_code == 400
    resp = await client.post("/api/generators", json={"target": "brak"})
    assert resp.status_code == 404
    resp = await client.post("/api/generators", json={"target": "zamowienia", "source": "records"})
    assert resp.status_code == 400


async def test_wybrane_rekordy_ida_jako_obiekty(client: AsyncClient) -> None:
    await _setup(client)
    await client.post(
        "/api/objects",
        json={"key": "towar", "fields": [{"key": "n"}, {"key": "meta", "type": "json"}]},
    )
    ids = []
    for name in ("A", "B", "C"):
        rec = await client.post(
            "/api/objects/towar/records", json={"n": name, "meta": '{"kolor": "' + name + '"}'}
        )
        ids.append(rec.json()["id"])
    resp = await client.post(
        "/api/generators?wait=true",
        json={
            "target": "zamowienia",
            "scenario": "series",
            "count": 4,
            "source": "records",
            "object": "towar",
            "record_ids": [ids[2], ids[0]],
        },
    )
    assert resp.json()["sent"] == 4, resp.text
    payloads = [e["payload"] for e in await _events(client)]
    assert sorted(p["n"] for p in payloads) == ["A", "A", "C", "C"]
    assert all(p["meta"] == {"kolor": p["n"]} and p["id"] in ids for p in payloads)


async def test_nieznany_rekord_odrzucony(client: AsyncClient) -> None:
    await _setup(client)
    await client.post("/api/objects", json={"key": "towar", "fields": [{"key": "n"}]})
    resp = await client.post(
        "/api/generators",
        json={"target": "zamowienia", "source": "records", "object": "towar", "record_ids": ["x"]},
    )
    assert resp.status_code == 400, resp.text
