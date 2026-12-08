"""Relacje obiektów: graf z pól referencji i rozwijanie `expand` w API rekordów."""

from typing import Any

from httpx import AsyncClient


async def _obj(client: AsyncClient, key: str, fields: list[dict[str, Any]]) -> None:
    resp = await client.post("/api/objects", json={"key": key, "name": key, "fields": fields})
    assert resp.status_code == 200, resp.text


async def _rec(client: AsyncClient, key: str, data: dict[str, Any]) -> str:
    resp = await client.post(f"/api/objects/{key}/records", json=data)
    assert resp.status_code == 200, resp.text
    return str(resp.json()["id"])


async def _shop(client: AsyncClient) -> dict[str, str]:
    """client ← order ← order-product → product; PESEL klienta maskowany."""
    await _obj(
        client,
        "client",
        [{"key": "name", "type": "text"}, {"key": "pesel", "type": "text", "masked": True}],
    )
    await _obj(client, "product", [{"key": "sku", "type": "text"}])
    await _obj(
        client,
        "order",
        [
            {"key": "number", "type": "text"},
            {"key": "client", "type": "reference", "reference": "client"},
        ],
    )
    await _obj(
        client,
        "order-product",
        [
            {"key": "order", "type": "reference", "reference": "order"},
            {"key": "product", "type": "reference", "reference": "product"},
            {"key": "qty", "type": "number"},
        ],
    )
    ids = {
        "client": await _rec(client, "client", {"name": "Kowalski", "pesel": "90010112345"}),
        "product": await _rec(client, "product", {"sku": "SKU-1"}),
    }
    ids["order"] = await _rec(client, "order", {"number": "Z/1", "client": ids["client"]})
    ids["order2"] = await _rec(client, "order", {"number": "Z/2"})
    ids["line1"] = await _rec(
        client, "order-product", {"order": ids["order"], "product": ids["product"], "qty": 2}
    )
    ids["line2"] = await _rec(client, "order-product", {"order": ids["order"], "qty": 1})
    return ids


async def test_graf_relacji_do_przodu_i_wstecz(client: AsyncClient) -> None:
    await _shop(client)
    rels = (await client.get("/api/objects/order/relations")).json()
    assert {(r["name"], r["kind"], r["target"]) for r in rels} == {
        ("client", "one", "client"),
        ("order-product", "many", "order-product"),
    }
    client_rels = (await client.get("/api/objects/client/relations")).json()
    assert [(r["name"], r["kind"], r["field"]) for r in client_rels] == [
        ("order", "many", "client")
    ]


async def test_expand_do_przodu_i_wstecz_z_maskowaniem(client: AsyncClient) -> None:
    ids = await _shop(client)
    resp = await client.get(f"/api/objects/records/{ids['order']}?expand=client,order-product")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["client"]["id"] == ids["client"]
    assert data["client"]["name"] == "Kowalski"
    assert data["client"]["pesel"].endswith("2345") and data["client"]["pesel"].startswith("*")
    assert [line["id"] for line in data["order-product"]] == [ids["line1"], ids["line2"]]

    plain = (await client.get(f"/api/objects/records/{ids['order']}")).json()["data"]
    assert plain["client"] == ids["client"]  # bez expand odpowiedź bez zmian
    assert "order-product" not in plain


async def test_expand_na_liscie_i_zagniezdzony(client: AsyncClient) -> None:
    ids = await _shop(client)
    rows = (
        await client.get("/api/objects/order/records?expand=client,order-product.product")
    ).json()
    by_id = {r["id"]: r["data"] for r in rows}
    assert by_id[ids["order2"]]["client"] is None
    assert by_id[ids["order2"]]["order-product"] == []
    lines = by_id[ids["order"]]["order-product"]
    assert lines[0]["product"]["sku"] == "SKU-1"
    assert lines[1]["product"] is None


async def test_expand_nieznana_relacja_i_za_gleboko(client: AsyncClient) -> None:
    ids = await _shop(client)
    resp = await client.get(f"/api/objects/records/{ids['order']}?expand=supplier")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "objects.unknown_relation"
    assert "client" in resp.json()["error"]["message"]

    resp = await client.get(f"/api/objects/records/{ids['order']}?expand=a.b.c.d.e.f")
    assert resp.json()["error"]["code"] == "objects.expand_too_deep"


async def test_dwa_pola_do_tego_samego_celu_i_reverse_name(client: AsyncClient) -> None:
    await _obj(client, "account", [{"key": "iban", "type": "text"}])
    await _obj(
        client,
        "transfer",
        [
            {"key": "source", "type": "reference", "reference": "account"},
            {
                "key": "dest",
                "type": "reference",
                "reference": "account",
                "reverse_name": "incoming",
            },
        ],
    )
    rels = (await client.get("/api/objects/account/relations")).json()
    assert {r["name"] for r in rels} == {"transfer_by_source", "incoming"}


async def test_kolizja_nazwy_relacji(client: AsyncClient) -> None:
    await _obj(client, "client", [{"key": "orders", "type": "text"}])
    resp = await client.post(
        "/api/objects",
        json={
            "key": "order",
            "name": "order",
            "fields": [
                {
                    "key": "client",
                    "type": "reference",
                    "reference": "client",
                    "reverse_name": "orders",
                }
            ],
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "objects.relation_name_taken"
    assert (await client.get("/api/objects/order")).status_code == 404


async def test_relacja_do_samego_siebie_i_usuniety_rekord(client: AsyncClient) -> None:
    await _obj(client, "category", [{"key": "name", "type": "text"}])
    resp = await client.put(
        "/api/objects/category",
        json={
            "fields": [
                {"key": "name", "type": "text"},
                {
                    "key": "parent",
                    "type": "reference",
                    "reference": "category",
                    "reverse_name": "children",
                },
            ]
        },
    )
    assert resp.status_code == 200, resp.text
    root = await _rec(client, "category", {"name": "root"})
    leaf = await _rec(client, "category", {"name": "leaf", "parent": root})
    tree = (await client.get(f"/api/objects/records/{root}?expand=children.parent")).json()["data"]
    assert tree["children"][0]["id"] == leaf
    assert tree["children"][0]["parent"]["id"] == root

    await client.delete(f"/api/objects/records/{root}")
    data = (await client.get(f"/api/objects/records/{leaf}?expand=parent")).json()["data"]
    assert data["parent"] is None


async def test_zmiana_reverse_name_przez_aktualizacje(client: AsyncClient) -> None:
    await _shop(client)
    obj = (await client.get("/api/objects/order")).json()
    fields = [{**f, "reverse_name": "orders"} if f["key"] == "client" else f for f in obj["fields"]]
    resp = await client.put(f"/api/objects/{obj['id']}", json={"fields": fields})
    assert resp.status_code == 200, resp.text
    rels = (await client.get("/api/objects/client/relations")).json()
    assert [r["name"] for r in rels] == ["orders"]


async def test_expand_w_glab_i_tolerancyjnie(client: AsyncClient) -> None:
    """Zamówienie → pozycje → produkt → pozycje produktu → zamówienie (5 poziomów);
    `strict=False` pomija gałąź z nieznaną relacją i rozwija resztę."""
    from app.core import db as dbmod
    from modules.objects import expand_records, get_object_by_key, parse_expand

    ids = await _shop(client)
    path = "order-product.product.order-product.order.client"
    resp = await client.get(f"/api/objects/records/{ids['order']}?expand={path}")
    assert resp.status_code == 200, resp.text
    line = resp.json()["data"]["order-product"][0]
    assert line["product"]["sku"] == "SKU-1"
    assert line["product"]["order-product"][0]["order"]["client"]["name"] == "Kowalski"

    items = [{"id": ids["order"], "client": ids["client"]}]
    tree = parse_expand("client,order-product.supplier")
    async with dbmod.holder.sessionmaker() as session:
        obj = await get_object_by_key(session, "order")
        await expand_records(session, obj, items, tree, strict=False)
    assert items[0]["client"]["name"] == "Kowalski"
    assert len(items[0]["order-product"]) == 2


async def test_zmiana_klucza_pola_migruje_rekordy_id_i_komunikaty(client: AsyncClient) -> None:
    ids = await _shop(client)
    order = (await client.get("/api/objects/order")).json()
    resp = await client.put(f"/api/objects/{order['id']}", json={"id_field": "number"})
    assert resp.status_code == 200, resp.text
    # komunikat klienta niesie zamówienia z ich klientem (relacja do przodu nazwana kluczem pola)
    cl = (await client.get("/api/objects/client")).json()
    resp = await client.put(f"/api/objects/{cl['id']}", json={"publish_expand": ["order.client"]})
    assert resp.status_code == 200, resp.text

    resp = await client.post(
        f"/api/objects/{order['id']}/fields/client/rename", json={"key": "buyer"}
    )
    assert resp.status_code == 200, resp.text
    resp = await client.post(f"/api/objects/{order['id']}/fields/number/rename", json={"key": "nr"})
    assert resp.status_code == 200, resp.text
    saved = resp.json()
    assert [f["key"] for f in saved["fields"]] == ["nr", "buyer"]
    assert saved["id_field"] == "nr"

    rec = (await client.get(f"/api/objects/records/{ids['order']}")).json()
    assert rec["data"]["nr"] == "Z/1" and rec["data"]["buyer"] == ids["client"]
    assert "client" not in rec["data"] and "number" not in rec["data"]
    assert (await client.get("/api/objects/client")).json()["publish_expand"] == ["order.buyer"]
    rels = (await client.get("/api/objects/order/relations")).json()
    assert ("buyer", "one") in {(r["name"], r["kind"]) for r in rels}


async def test_zmiana_klucza_pola_odrzuca_zajety_klucz(client: AsyncClient) -> None:
    await _shop(client)
    order = (await client.get("/api/objects/order")).json()
    resp = await client.post(
        f"/api/objects/{order['id']}/fields/client/rename", json={"key": "number"}
    )
    assert resp.status_code == 400
    resp = await client.post(f"/api/objects/{order['id']}/fields/nope/rename", json={"key": "x"})
    assert resp.status_code == 404


async def test_identyfikator_zamiast_wewnetrznego_id_i_referencji(client: AsyncClient) -> None:
    """Obiekt z `id_field` jedzie bez wewnętrznego `id`, a referencje do niego to wartość
    identyfikatora — także w rozwiniętych relacjach; wejściowe referencje też tak przyjmuje."""
    from app.core import db as dbmod
    from modules.objects import (
        create_record,
        expand_records,
        get_object_by_key,
        parse_expand,
        present_records,
        query_records,
    )

    ids = await _shop(client)
    for key, field in (("order", "number"), ("client", "name")):
        obj = (await client.get(f"/api/objects/{key}")).json()
        resp = await client.put(f"/api/objects/{obj['id']}", json={"id_field": field})
        assert resp.status_code == 200, resp.text

    tree = parse_expand("order-product,client")
    async with dbmod.holder.sessionmaker() as session:
        obj = await get_object_by_key(session, "order")
        items = [{"id": ids["order"], "number": "Z/1", "client": ids["client"]}]
        await expand_records(session, obj, items, tree)
        await present_records(session, obj, items, tree)
        order = items[0]
        assert "id" not in order
        # rozwinięty klient (relacja do przodu zasłania pole) też bez wewnętrznego id
        assert order["client"]["name"] == "Kowalski" and "id" not in order["client"]
        lines = order["order-product"]
        assert len(lines) == 2
        # pozycja zamówienia nie ma identyfikatora: zostaje jej id, a referencja do zamówienia to numer
        assert all("id" in line and line["order"] == "Z/1" for line in lines)

        # wejście: referencja jako identyfikator obiektu docelowego
        rec = await create_record(
            session, "u", "order-product", {"order": "Z/2", "product": ids["product"], "qty": 1}
        )
        assert rec.data_json["order"] == ids["order2"]
        line_obj = await get_object_by_key(session, "order-product")
        found = await query_records(session, line_obj.id, {"order": "Z/1"})
        assert {r.id for r in found} == {ids["line1"], ids["line2"]}
