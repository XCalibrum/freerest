"""W7 Rabbit: exchange i bindingi, argumenty kolejek, ack/nack, DLQ z `x-death`, replay, purge."""

from httpx import AsyncClient

from modules.queues import headers_match, topic_match


def test_dopasowanie_topic_i_headers() -> None:
    assert topic_match("zam.*.pl", "zam.nowe.pl")
    assert not topic_match("zam.*.pl", "zam.nowe.de.pl")
    assert topic_match("zam.#", "zam") and topic_match("#.pl", "a.b.pl")
    assert headers_match(
        {"x-match": "all", "kraj": "pl", "typ": "b2b"}, {"kraj": "pl", "typ": "b2b"}
    )
    assert not headers_match({"x-match": "all", "kraj": "pl", "typ": "b2b"}, {"kraj": "pl"})
    assert headers_match({"x-match": "any", "kraj": "pl", "typ": "b2b"}, {"kraj": "pl"})


async def _queue(client: AsyncClient, slug: str, **body) -> dict:
    resp = await client.post("/api/queues", json={"slug": slug, **body})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_routing_topic_i_headers_do_wlasciwych_kolejek(client: AsyncClient) -> None:
    for q in ("pl", "wszystko", "b2b"):
        await _queue(client, q)
    await client.post("/api/exchanges", json={"name": "zamowienia", "type": "topic"})
    await client.post(
        "/api/exchanges/zamowienia/bindings", json={"queue": "pl", "routing_key": "*.pl"}
    )
    await client.post(
        "/api/exchanges/zamowienia/bindings", json={"queue": "wszystko", "routing_key": "#"}
    )
    resp = await client.post(
        "/api/exchanges/zamowienia/publish", json={"routing_key": "nowe.pl", "payload": {"n": 1}}
    )
    assert resp.json()["routed"] == ["pl", "wszystko"]
    resp = await client.post(
        "/api/exchanges/zamowienia/publish", json={"routing_key": "nowe.de", "payload": {}}
    )
    assert resp.json()["routed"] == ["wszystko"]
    await client.post("/api/exchanges", json={"name": "naglowki", "type": "headers"})
    await client.post(
        "/api/exchanges/naglowki/bindings",
        json={"queue": "b2b", "arguments": {"x-match": "all", "segment": "b2b"}},
    )
    resp = await client.post(
        "/api/exchanges/naglowki/publish", json={"headers": {"segment": "b2b"}, "payload": {}}
    )
    assert resp.json()["routed"] == ["b2b"]
    # zmiana typu istniejącego exchange to PRECONDITION_FAILED
    resp = await client.post("/api/exchanges", json={"name": "zamowienia", "type": "fanout"})
    assert resp.status_code == 409


async def test_walidacja_argumentow_jak_w_rabbit(client: AsyncClient) -> None:
    bad = [
        {"queue_type": "quorum", "exclusive": True},
        {"arguments": {"x-delivery-limit": 3}},
        {"arguments": {"x-overflow": "nie"}},
        {"arguments": {"x-max-priority": 300}},
        {"arguments": {"x-nieznany": 1}},
    ]
    for i, body in enumerate(bad):
        resp = await client.post("/api/queues", json={"slug": f"q{i}", **body})
        assert resp.status_code == 400, body
    q = await _queue(client, "kw", queue_type="quorum", arguments={"x-delivery-limit": 2})
    assert q["durable"] is True and q["arguments"] == {"x-delivery-limit": 2}
    resp = await client.put("/api/queues/kw/config", json={"queue_type": "classic"})
    assert resp.status_code == 409


async def test_priorytet_wlasciwosci_ack_i_prefetch(client: AsyncClient) -> None:
    await _queue(client, "zadania", arguments={"x-max-priority": 5})
    for prio in (1, 9, 3):
        await client.post(
            "/api/queues/zadania/messages",
            json={
                "payload": {"p": prio},
                "properties": {"priority": prio, "correlation_id": f"c{prio}", "reply_to": "odp"},
            },
        )
    got = (
        await client.post(
            "/api/queues/zadania/consume", json={"consumer": "w1", "count": 10, "prefetch": 2}
        )
    ).json()["messages"]
    assert [m["payload"]["p"] for m in got] == [9, 3]  # priorytet obcięty do 5, prefetch 2
    assert got[0]["priority"] == 5 and got[0]["properties"]["correlation_id"] == "c9"
    stats = (await client.get("/api/queues/zadania/stats")).json()
    assert (stats["ready"], stats["unacked"]) == (1, 2)
    assert stats["consumers"][0] == {
        **stats["consumers"][0],
        "tag": "w1",
        "prefetch": 2,
        "unacked": 2,
    }
    await client.post(f"/api/queues/zadania/messages/{got[0]['id']}/ack")
    await client.post(f"/api/queues/zadania/messages/{got[1]['id']}/nack", json={"requeue": True})
    again = (
        await client.post("/api/queues/zadania/consume", json={"consumer": "w1", "count": 5})
    ).json()
    assert {m["payload"]["p"] for m in again["messages"]} == {1, 3}
    assert next(m for m in again["messages"] if m["payload"]["p"] == 3)["redelivered"] is True


async def test_dlq_po_nack_ttl_max_length_i_delivery_limit(client: AsyncClient) -> None:
    await _queue(client, "platnosci", queue_type="quorum", arguments={"x-delivery-limit": 1})
    resp = await client.post("/api/queues/platnosci/dlq")
    assert resp.json() == {
        "exchange": "platnosci.dlx",
        "queue": "platnosci.dlq",
        "routing_key": "platnosci",
    }
    # 1) nack bez requeue
    await client.post("/api/queues/platnosci/messages", json={"payload": {"n": "nack"}})
    [m] = (await client.post("/api/queues/platnosci/consume", json={"count": 1})).json()["messages"]
    await client.post(f"/api/queues/platnosci/messages/{m['id']}/nack", json={"requeue": False})
    # 2) delivery-limit: dwa nieudane dostarczenia → DLQ
    await client.post("/api/queues/platnosci/messages", json={"payload": {"n": "limit"}})
    for _ in range(2):
        [m] = (await client.post("/api/queues/platnosci/consume", json={"count": 1})).json()[
            "messages"
        ]
        await client.post(f"/api/queues/platnosci/messages/{m['id']}/nack", json={"requeue": True})
    got = (await client.post("/api/queues/platnosci/consume", json={"count": 1})).json()
    assert got["messages"] == [] and got["dead_lettered"][0]["reason"] == "delivery_limit"
    dead = (await client.get("/api/queues/platnosci.dlq/messages")).json()
    reasons = {m["payload"]["n"]: m["headers"]["x-death"][0]["reason"] for m in dead}
    assert reasons == {"nack": "rejected", "limit": "delivery_limit"}
    assert dead[0]["headers"]["x-death"][0]["queue"] == "platnosci"
    # replay wraca na kolejkę źródłową z zachowanym x-death
    resp = await client.post("/api/queues/platnosci.dlq/replay", json={})
    assert resp.json() == {"replayed": 2}
    back = (await client.get("/api/queues/platnosci/stats")).json()
    assert back["ready"] == 2


async def test_ttl_i_max_length_dead_letter(client: AsyncClient) -> None:
    await _queue(client, "krotkie", arguments={"x-message-ttl": 0, "x-max-length": 10})
    await client.post("/api/queues/krotkie/dlq")
    await client.post("/api/queues/krotkie/messages", json={"payload": {"n": 1}})
    stats = (await client.get("/api/queues/krotkie/stats")).json()
    assert stats["ready"] == 0 and stats["dead"] == 1
    [dead] = (await client.get("/api/queues/krotkie.dlq/messages")).json()
    assert dead["headers"]["x-first-death-reason"] == "expired"

    await _queue(client, "male", arguments={"x-max-length": 2, "x-overflow": "drop-head"})
    await client.post("/api/queues/male/dlq")
    for n in range(3):
        await client.post("/api/queues/male/messages", json={"payload": {"n": n}})
    [dead] = (await client.get("/api/queues/male.dlq/messages")).json()
    assert dead["payload"] == {"n": 0} and dead["headers"]["x-death"][0]["reason"] == "maxlen"

    await _queue(client, "pelne", arguments={"x-max-length": 1, "x-overflow": "reject-publish"})
    await client.post("/api/queues/pelne/messages", json={"payload": {}})
    resp = await client.post("/api/queues/pelne/messages", json={"payload": {}})
    assert resp.status_code == 409


async def test_symulacja_odrzucen_stan_i_purge(client: AsyncClient) -> None:
    await _queue(client, "faktury")
    await client.post("/api/queues/faktury/dlq")
    await client.put(
        "/api/queues/faktury/config",
        json={"reject": {"when": {"field": "payload.kwota", "op": "gt", "value": 100}}},
    )
    for kwota in (10, 1000):
        await client.post("/api/queues/faktury/messages", json={"payload": {"kwota": kwota}})
    got = (
        await client.post("/api/queues/faktury/consume", json={"count": 5, "auto_ack": True})
    ).json()
    assert [m["payload"]["kwota"] for m in got["messages"]] == [10]
    assert got["dead_lettered"][0]["reason"] == "rejected"
    assert len((await client.get("/api/queues/faktury.dlq/messages")).json()) == 1
    await client.put("/api/queues/faktury/config", json={"state": "paused"})
    held = (
        await client.post("/api/queues/faktury/messages", json={"payload": {"kwota": 1}})
    ).json()
    assert held["state"] == "held"
    await client.put("/api/queues/faktury/config", json={"state": "ok"})
    assert (await client.get("/api/queues/faktury/stats")).json()["ready"] == 1
    assert (await client.delete("/api/queues/faktury/messages")).json() == {"purged": 1}
    await client.put("/api/queues/faktury/config", json={"state": "unavailable"})
    resp = await client.post("/api/queues/faktury/messages", json={"payload": {}})
    assert resp.status_code == 503


async def test_wiadomosci_stronicowane_offsetem_i_licznik(client: AsyncClient) -> None:
    await _queue(client, "strony")
    for n in range(5):
        await client.post("/api/queues/strony/messages", json={"payload": {"n": n}})
    assert (await client.get("/api/queues/strony/messages/count")).json() == {"total": 5}
    page = (await client.get("/api/queues/strony/messages?limit=2&offset=4")).json()
    assert len(page) == 1
