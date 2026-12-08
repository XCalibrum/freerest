"""Pakiet akceptacyjny W1–W7: scenariusze end-to-end przez API, tak jak użyje ich testowana aplikacja.

Uruchomienie samego pakietu: `cd backend && .venv/Scripts/python -m pytest -m acceptance`.
Kafka i Rabbit działają tu przez porty (symulacja w bazie); prawdziwe brokery — `test_real_brokers.py`.
"""

import asyncio

import pytest
from httpx import AsyncClient

from modules.events import murmur2

pytestmark = pytest.mark.acceptance


async def test_w1_w6_paczka_mock_rest_binding_log_i_aktywnosc(client: AsyncClient) -> None:
    """Instalacja paczki → REST z kluczem → odpowiedź z bindingiem → event i komunikat → kto się łączy."""
    assert (await client.post("/api/packages/klienty/install")).status_code == 200
    body = {"firstName": "Jan", "lastName": "Kowalski", "pesel": "90010112345"}
    denied = await client.post("/mock/klienty/klienty/customers", json=body)
    assert denied.status_code == 401
    resp = await client.post(
        "/mock/klienty/klienty/customers", json=body, headers={"x-api-key": "klienty-klucz"}
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["status"] == "aktywny"
    got = (
        await client.get(
            f"/mock/klienty/klienty/customers/{created['id']}",
            headers={"x-api-key": "klienty-klucz"},
        )
    ).json()
    assert "Jan" in str(got)
    [event] = (await client.get("/api/topics/klient-operacje/events")).json()
    assert event["payload"] == {"typ": "utworzono", "id": created["id"]}
    [msg] = (await client.get("/api/queues/klienty-komunikaty/messages")).json()
    assert msg["payload"]["id"] == created["id"]
    activity = (await client.get("/api/systems/klienty/activity")).json()
    assert {"rest", "kafka", "rabbit"} <= {a["kind"] for a in activity}


async def test_w1_zewnetrzny_klient_publikuje_i_konsumuje(client: AsyncClient) -> None:
    """Zewnętrzny system wstawia na kanały freerest i czyta z nich; widać go jako podłączonego."""
    await client.post("/api/systems", json={"name": "Hurtownia"})
    await client.post("/api/topics", json={"slug": "zamowienia", "system": "hurtownia"})
    await client.post("/api/queues", json={"slug": "wysylki", "system": "hurtownia"})
    await client.post(
        "/api/topics/zamowienia/publish", json={"payload": {"nr": 1}, "source": "erp-zewn"}
    )
    await client.post("/api/queues/wysylki/messages", json={"payload": {"nr": 2}, "source": "wms"})
    records = (await client.get("/api/topics/zamowienia/consume?group=raporty&client=bi")).json()[
        "records"
    ]
    assert [r["payload"] for r in records] == [{"nr": 1}]
    msgs = (
        await client.post("/api/queues/wysylki/consume", json={"consumer": "kurier", "count": 5})
    ).json()["messages"]
    assert [m["payload"] for m in msgs] == [{"nr": 2}]
    kinds = {
        (a["kind"], a["client"])
        for a in (await client.get("/api/systems/hurtownia/activity")).json()
    }
    assert ("kafka", "erp-zewn") in kinds and ("rabbit", "wms") in kinds
    assert ("kafka-consumer", "raporty (bi)") in kinds and (
        "rabbit-consumer",
        "kurier (127.0.0.1)",
    ) in kinds


async def test_w2_obiekt_wystawia_komplet_uslug(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "CRM"})
    await client.post(
        "/api/objects", json={"key": "klient", "systems": ["crm"], "fields": [{"key": "imie"}]}
    )
    access = (await client.get("/api/systems/crm/access")).json()
    assert {s["slug"] for s in access["services"]} == {"klient-rest", "klient-soap"}
    assert (
        await client.post("/mock/crm/klient-rest/klient", json={"imie": "Ala"})
    ).status_code == 201
    assert len((await client.get("/api/topics/klient-crm-topic/events")).json()) == 1


async def test_w3_definicja_z_pliku_i_round_trip(client: AsyncClient) -> None:
    definition = (
        "openapi: 3.0.0\ninfo: {title: Mini, version: '1'}\npaths:\n  /ping:\n    get:\n"
        "      responses:\n        '200':\n          description: ok\n          content:\n"
        "            application/json:\n              example: {pong: true}\n"
    )
    resp = await client.post(
        "/api/openapi/import", json={"definition": definition, "system": "mini"}
    )
    assert resp.status_code == 200, resp.text
    assert (await client.get("/mock/mini/mini/ping")).json() == {"pong": True}
    pkg = (await client.get("/api/packages/mini/export")).json()
    assert (await client.post("/api/packages/import", json=pkg)).status_code == 200
    assert (await client.get("/api/packages/mini/export")).json()["endpoints"] == pkg["endpoints"]


async def test_w4_generator_n_komunikatow_z_czestotliwoscia(client: AsyncClient) -> None:
    await client.post("/api/topics", json={"slug": "tick"})
    run = (
        await client.post(
            "/api/generators?wait=true",
            json={"target": "tick", "scenario": "series", "count": 5, "interval_ms": 20},
        )
    ).json()
    assert run["status"] == "done" and run["sent"] == 5
    events = (await client.get("/api/topics/tick/events")).json()
    assert sorted(e["payload"]["seq"] for e in events) == [1, 2, 3, 4, 5]


async def test_w5_awaria_i_powrot(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "Bank"})
    await client.post("/api/objects", json={"key": "konto", "systems": ["bank"]})
    sid = (await client.get("/api/objects/konto/exposure?system=bank")).json()["rest"]["service_id"]
    for mode, status in (("unavailable", 503), ("error", 500)):
        await client.put(f"/api/services/{sid}/fault", json={"fault_mode": mode})
        assert (await client.get("/mock/bank/konto-rest/konto")).status_code == status
    await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "ok"})
    assert (await client.get("/mock/bank/konto-rest/konto")).status_code == 200


async def test_w7_dlq_dlt_i_replay(client: AsyncClient) -> None:
    """Odrzucenie przez konsumenta / TTL / limit dostarczeń → DLQ/DLT z przyczyną → replay wraca."""
    await client.post(
        "/api/queues",
        json={"slug": "q", "queue_type": "quorum", "arguments": {"x-delivery-limit": 0}},
    )
    await client.post("/api/queues/q/dlq")
    await client.post("/api/queues/q/messages", json={"payload": {"n": 1}})
    [m] = (await client.post("/api/queues/q/consume", json={"count": 1})).json()["messages"]
    await client.post(f"/api/queues/q/messages/{m['id']}/nack", json={"requeue": True})
    dead = (await client.post("/api/queues/q/consume", json={"count": 1})).json()["dead_lettered"]
    assert dead[0]["reason"] == "delivery_limit"
    [dlq] = (await client.get("/api/queues/q.dlq/messages")).json()
    assert dlq["headers"]["x-death"][0]["reason"] == "delivery_limit"
    assert (await client.post("/api/queues/q.dlq/replay", json={})).json() == {"replayed": 1}

    await client.post(
        "/api/topics",
        json={"slug": "t", "config": {"dead_letter": True, "reject": {"percent": 100}}},
    )
    await client.post("/api/topics/t/publish", json={"payload": {"x": 1}})
    got = (await client.get("/api/topics/t/consume?group=g")).json()
    assert got["records"] == [] and got["dead_lettered"][0]["to"] == "t.DLT"
    assert (await client.post("/api/topics/t.DLT/replay", json={})).json()["replayed"] == 1


async def test_w7_partycje_po_kluczu_i_routing_exchange(client: AsyncClient) -> None:
    await client.post("/api/topics", json={"slug": "k", "config": {"partitions": 5}})
    parts = set()
    for _ in range(3):
        rec = (
            await client.post("/api/topics/k/publish", json={"payload": {}, "key": "abc"})
        ).json()
        parts.add(rec["partition"])
    assert parts == {(murmur2(b"abc") & 0x7FFFFFFF) % 5}
    for q in ("pl", "b2b"):
        await client.post("/api/queues", json={"slug": q})
    await client.post("/api/exchanges", json={"name": "ev", "type": "topic"})
    await client.post("/api/exchanges/ev/bindings", json={"queue": "pl", "routing_key": "*.pl"})
    await client.post("/api/exchanges", json={"name": "hd", "type": "headers"})
    await client.post(
        "/api/exchanges/hd/bindings",
        json={"queue": "b2b", "arguments": {"x-match": "any", "seg": "b2b"}},
    )
    assert (
        await client.post("/api/exchanges/ev/publish", json={"routing_key": "a.pl", "payload": {}})
    ).json()["routed"] == ["pl"]
    assert (
        await client.post(
            "/api/exchanges/hd/publish", json={"headers": {"seg": "b2b"}, "payload": {}}
        )
    ).json()["routed"] == ["b2b"]


async def test_w4_strumien_zatrzymany(client: AsyncClient) -> None:
    await client.post("/api/queues", json={"slug": "strumien"})
    run = (
        await client.post(
            "/api/generators",
            json={
                "target_kind": "queue",
                "target": "strumien",
                "scenario": "stream",
                "count": 0,
                "interval_ms": 5,
            },
        )
    ).json()
    await asyncio.sleep(0.1)
    stopped = (await client.post(f"/api/generators/{run['id']}/stop")).json()
    assert stopped["status"] == "stopped" and stopped["sent"] > 0
