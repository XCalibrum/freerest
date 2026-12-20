"""Safer łącznika: komunikat z tematu/kolejki przy niedostępnym systemie docelowym nie przepada."""

from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import select

from app.core import db
from app.core.db import utcnow
from modules.connectors import safer
from modules.connectors.models import SaferEntry
from modules.connectors.tests.test_async_inbound import _events, _setup
from modules.connectors.transports import TargetResult
from modules.queues import queue_messages

DOWN = TargetResult("connection", message="refused")
OK = TargetResult("ok", 200, body={"state": "ok"})


async def _enable(client: AsyncClient, slug: str, **cfg) -> None:
    body = {"enabled": True, "retry_interval_s": 1, "max_attempts": 3, **cfg}
    resp = await client.patch(f"/api/connectors/{slug}", json={"safer": body})
    assert resp.status_code == 200, resp.text


async def _tick(minutes: int = 1) -> int:
    async with db.holder.sessionmaker() as s:
        return await safer.process_due(s, utcnow() + timedelta(minutes=minutes))


async def _publish(client: AsyncClient, corr: str, n: int = 1) -> None:
    resp = await client.post(
        "/api/topics/zam-in/publish",
        json={"payload": {"orderId": n}, "headers": {"correlation_id": corr}},
    )
    assert resp.status_code == 200, resp.text


async def test_domyslnie_wylaczony_niedostepny_system_nie_odklada(
    client: AsyncClient, monkeypatch
) -> None:
    await _setup(client, monkeypatch, DOWN)
    assert (await client.get("/api/connectors/zam-k")).json()["safer"]["enabled"] is False
    await _publish(client, "k-1")
    assert (await client.get("/api/connectors/zam-k/safer")).json() == []


async def test_niedostepny_system_odklada_a_po_powrocie_przekazuje(
    client: AsyncClient, monkeypatch
) -> None:
    fake = await _setup(client, monkeypatch, DOWN)
    await _enable(client, "zam-k")
    await _publish(client, "k-1")
    assert await _events("zam-out") == []  # brak odpowiedzi: komunikat czeka
    [entry] = (await client.get("/api/connectors/zam-k/safer")).json()
    assert entry["state"] == "pending" and entry["attempts"] == 1
    assert entry["correlation_id"] == "k-1" and entry["last_error"].startswith("connection")
    fake.result = OK
    assert await _tick() == 1
    [reply] = await _events("zam-out")
    assert reply.headers_json["correlation_id"] == "k-1" and reply.payload_json == {"status": "OK"}
    assert (await client.get("/api/connectors/zam-k/safer")).json() == []


async def test_blad_zwrocony_przez_system_nie_jest_niedostepnoscia(
    client: AsyncClient, monkeypatch
) -> None:
    await _setup(client, monkeypatch, TargetResult("http_error", 404, body={}))
    await _enable(client, "zam-k")
    await _publish(client, "k-2")
    assert (await client.get("/api/connectors/zam-k/safer")).json() == []
    [reply] = await _events("zam-out")
    assert reply.headers_json["status"] == "404"


async def test_po_n_probach_wpis_failed_zostaje_do_recznego_usuniecia(
    client: AsyncClient, monkeypatch
) -> None:
    await _setup(client, monkeypatch, DOWN)
    await _enable(client, "zam-k", max_attempts=3)
    await _publish(client, "k-3")
    for _ in range(5):
        await _tick()
    [entry] = (await client.get("/api/connectors/zam-k/safer")).json()
    assert (
        entry["state"] == "failed" and entry["attempts"] == 3 and entry["next_attempt_at"] is None
    )
    assert await _tick() == 0  # failed nie wraca samo
    assert (await client.delete(f"/api/connectors/zam-k/safer/{entry['id']}")).status_code == 204
    assert (await client.get("/api/connectors/zam-k/safer")).json() == []


async def test_reczne_ponowienie_wpisu_failed(client: AsyncClient, monkeypatch) -> None:
    fake = await _setup(client, monkeypatch, DOWN)
    await _enable(client, "zam-k", max_attempts=1)
    await _publish(client, "k-4")
    [entry] = (await client.get("/api/connectors/zam-k/safer")).json()
    assert entry["state"] == "failed"
    still = await client.post(f"/api/connectors/zam-k/safer/{entry['id']}/retry")
    assert still.json()["delivered"] is False and still.json()["entry"]["state"] == "failed"
    fake.result = OK
    done = await client.post(f"/api/connectors/zam-k/safer/{entry['id']}/retry")
    assert done.json() == {"delivered": True, "entry": None}
    assert len(await _events("zam-out")) == 1


async def test_kolejnosc_nowy_komunikat_nie_wyprzedza_odlozonego(
    client: AsyncClient, monkeypatch
) -> None:
    fake = await _setup(client, monkeypatch, DOWN)
    await _enable(client, "zam-k", retry_interval_s=60)
    await _publish(client, "a", 1)
    fake.result = OK  # system wrócił, ale „a” czeka na swój termin
    await _publish(client, "b", 2)
    assert await _events("zam-out") == []
    entries = (await client.get("/api/connectors/zam-k/safer")).json()
    assert [e["correlation_id"] for e in entries] == ["a", "b"]
    assert await _tick(minutes=2) == 2
    assert [e.headers_json["correlation_id"] for e in reversed(await _events("zam-out"))] == [
        "a",
        "b",
    ]
    assert fake.payloads == [{"nr": 1}, {"nr": 1}, {"nr": 2}]


async def test_najstarszy_niedostepny_blokuje_mlodsze_ale_failed_nie_blokuje(
    client: AsyncClient, monkeypatch
) -> None:
    fake = await _setup(client, monkeypatch, DOWN)
    await _enable(client, "zam-k", max_attempts=2)
    await _publish(client, "a", 1)
    await _publish(client, "b", 2)
    await _tick()  # a: 2. próba -> failed; b dostaje swoją próbę w tym samym obiegu
    states = {
        e["correlation_id"]: e["state"]
        for e in (await client.get("/api/connectors/zam-k/safer")).json()
    }
    assert states["a"] == "failed"
    fake.result = OK
    assert await _tick() == 1
    assert [e.headers_json["correlation_id"] for e in await _events("zam-out")] == ["b"]


async def test_kolejka_rabbit_skonsumowany_komunikat_nie_ginie(
    client: AsyncClient, monkeypatch
) -> None:
    fake = await _setup(client, monkeypatch, DOWN)
    await _enable(client, "zam-r")
    await client.post(
        "/api/queues/kol-in/messages", json={"payload": {"orderId": 1, "meta": {"corr": "q-1"}}}
    )
    [entry] = (await client.get("/api/connectors/zam-r/safer")).json()
    assert entry["source"] == "rabbit" and entry["channel"] == "kol-in"
    fake.result = OK
    assert await _tick() == 1
    async with db.holder.sessionmaker() as s:
        [reply] = await queue_messages(s, "kol-out")
    assert reply.payload_json["status"] == "OK" and reply.properties_json["correlation_id"] == "q-1"


async def test_walidacja_ustawien_i_usuniecie_lacznika_kasuje_wpisy(
    client: AsyncClient, monkeypatch
) -> None:
    await _setup(client, monkeypatch, DOWN)
    bad = await client.patch("/api/connectors/zam-k", json={"safer": {"max_attempts": 0}})
    assert bad.status_code in (400, 422)
    await _enable(client, "zam-k")
    await _publish(client, "k-9")
    assert (await client.delete("/api/connectors/zam-k")).status_code == 204
    async with db.holder.sessionmaker() as s:
        assert list(await s.scalars(select(SaferEntry))) == []
