"""W7 Kafka: konfiguracja tematu, partycjonowanie po kluczu, grupy z lagiem, DLT/retry, replay."""

from httpx import AsyncClient

from modules.events import murmur2


async def _topic(client: AsyncClient, slug: str = "platnosci", **config) -> dict:
    resp = await client.post("/api/topics", json={"slug": slug, "config": config})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _pub(client: AsyncClient, slug: str, payload: dict, **kw) -> dict:
    resp = await client.post(f"/api/topics/{slug}/publish", json={"payload": payload, **kw})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_konfiguracja_walidowana_jak_w_kafce(client: AsyncClient) -> None:
    topic = await _topic(client, partitions=3, cleanup_policy="compact", retention_ms=1000)
    assert topic["config"]["partitions"] == 3
    resp = await client.put("/api/topics/platnosci/config", json={"partitions": 2})
    assert resp.status_code == 400
    assert "tylko zwiększyć" in resp.json()["error"]["issues"][0]
    for bad in ({"cleanup_policy": "x"}, {"replication_factor": 5}, {"retention_ms": -5}):
        assert (await client.put("/api/topics/platnosci/config", json=bad)).status_code == 400
    resp = await client.put("/api/topics/platnosci/config", json={"partitions": 6})
    assert resp.json()["config"]["partitions"] == 6


async def test_klucz_wyznacza_partycje_i_offsety(client: AsyncClient) -> None:
    await _topic(client, partitions=4)
    first = await _pub(client, "platnosci", {"n": 1}, key="klient-7", headers={"trace": "a"})
    second = await _pub(client, "platnosci", {"n": 2}, key="klient-7")
    expected = (murmur2(b"klient-7") & 0x7FFFFFFF) % 4
    assert first["partition"] == second["partition"] == expected
    assert (first["offset"], second["offset"]) == (0, 1)
    assert first["headers"] == {"trace": "a"} and first["key"] == "klient-7"


async def test_limity_schemat_i_compact(client: AsyncClient) -> None:
    await _topic(
        client,
        max_message_bytes=50,
        schema={
            "type": "object",
            "required": ["kwota"],
            "properties": {"kwota": {"type": "number"}},
        },
    )
    resp = await client.post("/api/topics/platnosci/publish", json={"payload": {"x": 1}})
    assert resp.status_code == 400 and "kwota" in resp.json()["error"]["issues"][0]
    resp = await client.post(
        "/api/topics/platnosci/publish", json={"payload": {"kwota": 1, "opis": "x" * 100}}
    )
    assert resp.status_code == 413
    await _topic(client, "stany", cleanup_policy="compact")
    resp = await client.post("/api/topics/stany/publish", json={"payload": {"s": 1}})
    assert resp.json()["error"]["code"] == "events.key_required"
    await _pub(client, "stany", {"s": 1}, key="a")
    await _pub(client, "stany", {"s": 2}, key="a")
    events = (await client.get("/api/topics/stany/events")).json()
    assert [e["payload"] for e in events] == [{"s": 2}]


async def test_grupy_konsumentow_lag_i_reset(client: AsyncClient) -> None:
    await _topic(client, partitions=2)
    for i in range(5):
        await _pub(client, "platnosci", {"i": i})
    resp = await client.get("/api/topics/platnosci/consume?group=ksiegowosc&client=app-1&max=3")
    assert len(resp.json()["records"]) == 3
    [group] = (await client.get("/api/topics/platnosci/groups")).json()
    assert group["group"] == "ksiegowosc" and group["clients"] == ["app-1"]
    assert group["lag"] == 2
    assert {p["partition"] for p in group["partitions"]} == {0, 1}
    rest = (await client.get("/api/topics/platnosci/consume?group=ksiegowosc")).json()
    assert len(rest["records"]) == 2
    resp = await client.post(
        "/api/topics/platnosci/groups/ksiegowosc/reset", json={"to": "earliest"}
    )
    assert resp.json()[0]["lag"] == 5
    again = (await client.get("/api/topics/platnosci/consume?group=ksiegowosc")).json()
    assert len(again["records"]) == 5


async def test_odrzucenia_trafiaja_przez_retry_do_dlt_i_replay(client: AsyncClient) -> None:
    await _topic(
        client,
        retries=1,
        reject={"when": {"field": "payload.kwota", "op": "gt", "value": 100}},
    )
    slugs = [t["slug"] for t in (await client.get("/api/topics")).json()]
    assert slugs == ["platnosci", "platnosci.DLT", "platnosci.retry-1"]
    await _pub(client, "platnosci", {"kwota": 5}, key="k")
    await _pub(client, "platnosci", {"kwota": 500}, key="k")
    got = (await client.get("/api/topics/platnosci/consume?group=app")).json()
    assert [r["payload"]["kwota"] for r in got["records"]] == [5]
    assert got["dead_lettered"][0]["to"] == "platnosci.retry-1"
    # konsument retry znów odrzuca → DLT z nagłówkami przyczyny i offsetu
    got = (await client.get("/api/topics/platnosci.retry-1/consume?group=app")).json()
    assert got["dead_lettered"][0]["to"] == "platnosci.DLT"
    [dead] = (await client.get("/api/topics/platnosci.DLT/events")).json()
    assert dead["headers"]["kafka_dlt-original-topic"] == "platnosci"
    assert dead["headers"]["kafka_dlt-original-offset"] == "1"
    assert dead["headers"]["kafka_dlt-exception-message"] == "symulowane odrzucenie"
    # replay wraca na temat źródłowy bez nagłówków DLT
    resp = await client.post("/api/topics/platnosci.DLT/replay", json={})
    assert resp.json() == {"replayed": 1, "to": "platnosci"}
    latest = (await client.get("/api/topics/platnosci/events")).json()[0]
    assert latest["payload"] == {"kwota": 500} and latest["source"] == "replay:platnosci.DLT"
    assert not any(k.startswith("kafka_dlt") for k in latest["headers"])
    assert (await client.delete("/api/topics/platnosci.DLT/events")).json() == {"purged": 1}


async def test_jawny_nack_i_wstrzymanie_tematu(client: AsyncClient) -> None:
    await _topic(client, dead_letter=True)
    rec = await _pub(client, "platnosci", {"a": 1})
    resp = await client.post(
        "/api/topics/platnosci/nack",
        json={"partition": 0, "offset": rec["offset"], "reason": "zły format"},
    )
    assert resp.json() == {"to": "platnosci.DLT"}
    await client.put("/api/topics/platnosci/config", json={"state": "paused"})
    held = await _pub(client, "platnosci", {"a": 2})
    assert held["status"] == "held"
    assert (await client.get("/api/topics/platnosci/consume?group=g")).json()["records"][-1][
        "payload"
    ] == {"a": 1}
    await client.put("/api/topics/platnosci/config", json={"state": "ok"})
    got = (await client.get("/api/topics/platnosci/consume?group=g")).json()["records"]
    assert [r["payload"] for r in got] == [{"a": 2}]
    await client.put("/api/topics/platnosci/config", json={"state": "unavailable"})
    resp = await client.post("/api/topics/platnosci/publish", json={"payload": {}})
    assert resp.status_code == 503


async def test_log_stronicowany_offsetem_i_licznik(client: AsyncClient) -> None:
    await _topic(client)
    for n in range(5):
        await _pub(client, "platnosci", {"n": n})
    assert (await client.get("/api/topics/platnosci/events/count")).json() == {"total": 5}
    page = (await client.get("/api/topics/platnosci/events?limit=2&offset=2")).json()
    assert [e["payload"]["n"] for e in page] == [2, 1]
