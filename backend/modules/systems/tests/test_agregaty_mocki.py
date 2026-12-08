"""Zapis zagnieżdżony przez mocki i zdarzenia agregatu (`{obiekt}.changed`)."""

from typing import Any

from httpx import AsyncClient

from modules.systems.tests.test_relacje_mocki import _env, _shop

ORDERS = "/mock/sklep/order-rest/order"
LINES = "/mock/sklep/order-product-rest/order-product"


async def _events(client: AsyncClient) -> list[dict[str, Any]]:
    rows = (await client.get("/api/topics/order-sklep-topic/events")).json()
    return [r["payload"] for r in rows]


async def _aggregate(client: AsyncClient) -> None:
    order = (await client.get("/api/objects/order")).json()
    resp = await client.put(
        f"/api/objects/{order['id']}", json={"publish_expand": ["order-product"]}
    )
    assert resp.status_code == 200, resp.text


async def _count(client: AsyncClient, key: str) -> int:
    return len((await client.get(f"/mock/sklep/{key}-rest/{key}")).json()["items"])


async def test_post_z_pozycjami_i_nowym_klientem(client: AsyncClient) -> None:
    await _shop(client)
    await _aggregate(client)
    resp = await client.post(
        ORDERS,
        json={
            "number": "Z/2",
            "client": {"name": "Nowak"},
            "order-product": [{"qty": 1}, {"qty": 2}],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["client"]["name"] == "Nowak"
    assert sorted(line["qty"] for line in body["order-product"]) == [1, 2]
    [event] = await _events(client)  # jedno zdarzenie, bez dodatkowego `.changed`
    assert event["event"] == "order.created"
    assert len(event["record"]["order-product"]) == 2


async def test_blad_pozycji_cofa_caly_zapis(client: AsyncClient) -> None:
    await _shop(client)
    resp = await client.post(
        ORDERS,
        json={"number": "Z/3", "client": {"name": "X"}, "order-product": [{"qty": "dużo"}]},
    )
    assert resp.status_code == 400, resp.text
    assert "order-product[0]" in resp.text
    assert await _count(client, "order") == 1
    assert await _count(client, "client") == 1
    assert await _count(client, "order-product") == 1


async def test_put_lista_to_pelny_stan(client: AsyncClient) -> None:
    ids = await _shop(client)
    url = f"{ORDERS}/{ids['order']}"
    resp = await client.put(
        url, json={"order-product": [{"id": ids["line"], "qty": 5}, {"qty": 7}]}
    )
    assert resp.status_code == 200, resp.text
    assert sorted(line["qty"] for line in resp.json()["order-product"]) == [5, 7]
    resp = await client.put(url, json={"number": "Z/1a"})  # bez klucza listy nic nie ginie
    assert await _count(client, "order-product") == 2
    resp = await client.put(url, json={"order-product": []})
    assert resp.status_code == 200, resp.text
    assert await _count(client, "order-product") == 0


async def test_soap_zapis_z_jedna_pozycja(client: AsyncClient) -> None:
    await _shop(client)
    resp = await client.post(
        "/soap/sklep/order-soap",
        content=_env("create_order", number="S/1", **{"order-product": "<qty>4</qty>"}),
    )
    assert resp.status_code == 201, resp.text
    assert "qty>4" in resp.text
    assert await _count(client, "order-product") == 2


async def test_zmiana_pozycji_publikuje_zmiane_zamowienia(client: AsyncClient) -> None:
    ids = await _shop(client)
    await _aggregate(client)
    resp = await client.post(LINES, json={"order": ids["order"], "qty": 9})
    assert resp.status_code == 201, resp.text
    added = (await _events(client))[0]
    assert added["event"] == "order.changed" and added["record"]["number"] == "Z/1"
    assert len(added["record"]["order-product"]) == 2

    await client.put(f"{LINES}/{ids['line']}", json={"qty": 8})
    await client.delete(f"{LINES}/{ids['line']}")
    events = await _events(client)
    assert [e["event"] for e in events] == ["order.changed"] * 3
    assert [line["qty"] for line in events[0]["record"]["order-product"]] == [9]
    queued = (await client.get("/api/queues/order-sklep-queue/messages")).json()
    assert len(queued) == 3


async def test_przeniesienie_pozycji_zmienia_oba_zamowienia(client: AsyncClient) -> None:
    ids = await _shop(client)
    await _aggregate(client)
    other = (await client.post(ORDERS, json={"number": "Z/2"})).json()["id"]
    await client.put(f"{LINES}/{ids['line']}", json={"order": other})
    changed = [
        e["record"]["number"] for e in await _events(client) if e["event"] == "order.changed"
    ]
    assert sorted(changed) == ["Z/1", "Z/2"]


async def test_bez_listy_w_komunikacie_nie_ma_zdarzen(client: AsyncClient) -> None:
    ids = await _shop(client)
    await client.post(LINES, json={"order": ids["order"], "qty": 9})
    assert await _events(client) == []
