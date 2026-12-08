"""Relacje w wygenerowanych mockach: `expand`, sub-zasoby REST, operacje SOAP i synchronizacja."""

from typing import Any

from httpx import AsyncClient

ENV = (
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body><{op}>{inner}</{op}></soap:Body></soap:Envelope>"
)


def _env(op: str, **fields: str) -> str:
    return ENV.format(op=op, inner="".join(f"<{k}>{v}</{k}>" for k, v in fields.items()))


async def _obj(client: AsyncClient, key: str, fields: list[dict[str, Any]]) -> dict[str, Any]:
    resp = await client.post(
        "/api/objects", json={"key": key, "name": key, "systems": ["sklep"], "fields": fields}
    )
    assert resp.status_code == 200, resp.text
    return dict(resp.json())


async def _rec(client: AsyncClient, key: str, data: dict[str, Any]) -> str:
    resp = await client.post(f"/api/objects/{key}/records", json=data)
    assert resp.status_code == 200, resp.text
    return str(resp.json()["id"])


def _ref(key: str, target: str) -> dict[str, Any]:
    return {"key": key, "type": "reference", "reference": target}


async def _shop(client: AsyncClient) -> dict[str, str]:
    await client.post("/api/systems", json={"name": "Sklep"})
    await _obj(client, "client", [{"key": "name"}])
    await _obj(client, "order", [{"key": "number"}, _ref("client", "client")])
    await _obj(client, "order-product", [_ref("order", "order"), {"key": "qty", "type": "number"}])
    ids = {"client": await _rec(client, "client", {"name": "Kowalski"})}
    ids["order"] = await _rec(client, "order", {"number": "Z/1", "client": ids["client"]})
    ids["line"] = await _rec(client, "order-product", {"order": ids["order"], "qty": 3})
    return ids


async def _rest_paths(client: AsyncClient, key: str) -> set[str]:
    exp = (await client.get(f"/api/objects/{key}/exposure?system=sklep")).json()
    return {f"{e['method']} {e['path']}" for e in exp["rest"]["endpoints"]}


async def test_endpointy_relacji_wygenerowane_takze_wstecz(client: AsyncClient) -> None:
    await _shop(client)
    # order-product powstał po order — order i tak dostał sub-zasób relacji wstecznej
    paths = await _rest_paths(client, "order")
    assert {"GET /order/{id}/client", "GET /order/{id}/order-product"} <= paths
    assert "GET /client/{id}/order" in await _rest_paths(client, "client")
    exp = (await client.get("/api/objects/order/exposure?system=sklep")).json()
    assert {"get_order_client", "list_order_order-product"} <= {
        o["name"] for o in exp["soap"]["operations"]
    }


async def test_rest_expand_i_sub_zasoby(client: AsyncClient) -> None:
    ids = await _shop(client)
    base = "/mock/sklep/order-rest/order"

    plain = (await client.get(f"{base}/{ids['order']}")).json()
    assert plain["client"] == ids["client"]

    full = (await client.get(f"{base}/{ids['order']}?expand=client,order-product")).json()
    assert full["client"]["name"] == "Kowalski"
    assert full["order-product"][0]["qty"] == 3

    listed = (await client.get("/mock/sklep/order-rest/order?expand=client")).json()
    assert listed["items"][0]["client"]["id"] == ids["client"]

    one = await client.get(f"{base}/{ids['order']}/client")
    assert one.status_code == 200 and one.json()["name"] == "Kowalski"

    many = (await client.get(f"{base}/{ids['order']}/order-product?expand=order")).json()
    assert many["items"][0]["id"] == ids["line"]
    assert many["items"][0]["order"]["number"] == "Z/1"

    back = (await client.get(f"/mock/sklep/client-rest/client/{ids['client']}/order")).json()
    assert [o["id"] for o in back["items"]] == [ids["order"]]

    bad = await client.get(f"{base}/{ids['order']}?expand=supplier")
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "objects.unknown_relation"


async def test_pusta_relacja_do_przodu_to_404(client: AsyncClient) -> None:
    await _shop(client)
    lone = await _rec(client, "order", {"number": "Z/2"})
    resp = await client.get(f"/mock/sklep/order-rest/order/{lone}/client")
    assert resp.status_code == 404


async def test_soap_expand_i_operacje_relacji(client: AsyncClient) -> None:
    ids = await _shop(client)
    url = "/mock/sklep/order-soap".replace("/mock/", "/soap/")
    resp = await client.post(url, content=_env("get_order", id=ids["order"], expand="client"))
    assert resp.status_code == 200, resp.text
    assert "name>Kowalski</" in resp.text

    resp = await client.post(url, content=_env("list_order_order-product", id=ids["order"]))
    assert resp.status_code == 200, resp.text
    assert "qty>3" in resp.text

    resp = await client.post(url, content=_env("list_order", expand="client"))
    assert "name>Kowalski</" in resp.text  # `expand` nie jest filtrem


async def test_zdjecie_referencji_usuwa_endpointy_relacji(client: AsyncClient) -> None:
    await _shop(client)
    line = (await client.get("/api/objects/order-product")).json()
    fields = [f for f in line["fields"] if f["key"] != "order"]
    resp = await client.put(f"/api/objects/{line['id']}", json={"fields": fields})
    assert resp.status_code == 200, resp.text
    assert "GET /order/{id}/order-product" not in await _rest_paths(client, "order")

    await client.delete("/api/objects/order")
    assert "GET /client/{id}/order" not in await _rest_paths(client, "client")


async def test_awaria_endpointu_przetrwa_synchronizacje(client: AsyncClient) -> None:
    ids = await _shop(client)
    exp = (await client.get("/api/objects/order/exposure?system=sklep")).json()
    get_ep = next(e for e in exp["rest"]["endpoints"] if e["path"] == "/order/{id}")
    resp = await client.put(f"/api/endpoints/{get_ep['id']}/fault", json={"mode": "error"})
    assert resp.status_code == 200, resp.text
    await _obj(client, "invoice", [_ref("order", "order")])  # kaskada: sync obiektu order
    resp = await client.get(f"/mock/sklep/order-rest/order/{ids['order']}")
    assert resp.status_code >= 400


async def test_kontrakt_openapi_i_wsdl_z_relacjami(client: AsyncClient) -> None:
    await _shop(client)
    doc = (await client.get("/api/systems/sklep/openapi.json")).json()
    get_op = doc["paths"]["/mock/sklep/order-rest/order/{id}"]["get"]
    expand = next(p for p in get_op["parameters"] if p["name"] == "expand")
    assert "client" in expand["description"] and "order-product" in expand["description"]
    assert "/mock/sklep/order-rest/order/{id}/client" in doc["paths"]
    wsdl = (await client.get("/api/systems/sklep/services/order-soap/wsdl")).text
    assert "get_order_client" in wsdl and "expand" in wsdl


async def test_komunikaty_wzbogacone_o_relacje(client: AsyncClient) -> None:
    ids = await _shop(client)
    order = (await client.get("/api/objects/order")).json()
    assert order["publish_expand"] == []
    resp = await client.put(
        f"/api/objects/{order['id']}", json={"publish_expand": "client,order-product"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["publish_expand"] == ["client", "order-product"]

    created = await client.post(
        "/mock/sklep/order-rest/order", json={"number": "Z/9", "client": ids["client"]}
    )
    assert created.status_code == 201, created.text
    assert created.json()["client"] == ids["client"]  # odpowiedź mocka bez zmian

    [event] = (await client.get("/api/topics/order-sklep-topic/events")).json()
    assert event["payload"]["record"]["client"]["name"] == "Kowalski"
    assert event["payload"]["record"]["order-product"] == []
    [msg] = (await client.get("/api/queues/order-sklep-queue/messages")).json()
    assert msg["payload"]["record"]["client"]["id"] == ids["client"]

    bad = await client.put(f"/api/objects/{order['id']}", json={"publish_expand": ["supplier"]})
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "objects.unknown_relation"


async def test_generator_z_rekordow_z_relacjami(client: AsyncClient) -> None:
    ids = await _shop(client)
    resp = await client.post(
        "/api/generators?wait=true",
        json={
            "target_kind": "topic",
            "target": "order-sklep-topic",
            "source": "records",
            "object": "order",
            "expand": "client,order-product",
        },
    )
    assert resp.status_code == 200, resp.text
    [event] = (await client.get("/api/topics/order-sklep-topic/events")).json()
    assert event["payload"]["client"]["name"] == "Kowalski"
    assert event["payload"]["order-product"][0]["id"] == ids["line"]

    bad = await client.post(
        "/api/generators",
        json={"target": "order-sklep-topic", "source": "records", "object": "order", "expand": "x"},
    )
    assert bad.status_code == 400
