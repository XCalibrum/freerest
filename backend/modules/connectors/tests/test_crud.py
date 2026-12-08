"""Łącznik v2: CRUD, walidacja usług i operacji, połączenia, poświadczenie, adresy i ostrzeżenia."""

from httpx import AsyncClient

from modules.connectors.tests.helpers import EX_OP, TG_OP, connector


async def _create(client: AsyncClient, body: dict) -> dict:
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_crud_pustego_lacznika_i_duplikat(client: AsyncClient) -> None:
    conn = await _create(client, {"name": "CRM klient"})
    assert conn["slug"] == "crm-klient"
    assert conn["exposed"] == {"services": []} and conn["routes"] == []
    assert (await client.post("/api/connectors", json={"name": "CRM klient"})).status_code == 409
    resp = await client.patch("/api/connectors/crm-klient", json={"description": "opis"})
    assert resp.json()["description"] == "opis" and resp.json()["version"] == 2
    copy = (await client.post("/api/connectors/crm-klient/duplicate")).json()
    assert copy["slug"] == "crm-klient-2" and copy["enabled"] is False
    assert (await client.delete("/api/connectors/crm-klient")).status_code == 204
    assert (await client.get("/api/connectors/crm-klient")).status_code == 404


async def test_uslugi_i_operacje_dostaja_id_i_slug(client: AsyncClient) -> None:
    body = {
        "name": "Para",
        "exposed": {
            "services": [
                {
                    "name": "Klienci API",
                    "kind": "rest",
                    "operations": [{"method": "get", "path": "customers/{id}", "query": "a, b"}],
                },
                {"name": "Soap", "kind": "soap", "operations": [{"name": "Create Customer"}]},
            ]
        },
    }
    conn = await _create(client, body)
    rest, soap = conn["exposed"]["services"]
    assert rest["slug"] == "klienci-api" and rest["id"]
    op = rest["operations"][0]
    assert op["id"] and op["method"] == "GET" and op["path"] == "/customers/{id}"
    assert op["query"] == ["a", "b"] and op["name"] == "GET /customers/{id}"
    assert soap["operations"][0]["operation"] == "CreateCustomer"
    assert soap["soap_version"] == "1.1"


async def test_walidacja_per_rodzaj(client: AsyncClient) -> None:
    body = {
        "name": "Zła",
        "exposed": {
            "services": [
                {"name": "a", "kind": "rest", "operations": [{"method": "BREW", "path": "/x"}]},
                {"name": "a", "kind": "kafka", "operations": [{}]},
            ]
        },
        "target": {
            "services": [
                {"name": "c", "kind": "rest", "base_url": "ftp://x", "operations": []},
                {
                    "name": "d",
                    "kind": "rabbit",
                    "internal": False,
                    "url": "http://x",
                    "operations": [{}],
                },
            ]
        },
    }
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 400
    issues = resp.json()["error"]["issues"]
    for prefix in (
        "exposed.services[0].operations[0].method",
        "exposed.services[1].slug",
        "exposed.services[1].operations[0].topic",
        "target.services[0].base_url",
        "target.services[1].url",
        "target.services[1].operations[0].routing_key",
    ):
        assert any(i.startswith(prefix) for i in issues), (prefix, issues)


async def test_powtorzona_operacja_w_usludze(client: AsyncClient) -> None:
    body = connector()
    ops = body["exposed"]["services"][0]["operations"]
    ops.append({"method": "POST", "path": "/orders"})
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 400
    assert "już jest w tej usłudze" in " ".join(resp.json()["error"]["issues"])


async def test_polaczenie_do_usunietej_operacji_znika(client: AsyncClient) -> None:
    conn = await _create(client, connector())
    assert conn["routes"][0]["exposed_op"] == EX_OP
    target = conn["target"]
    target["services"][0]["operations"] = []
    conn = (await client.patch("/api/connectors/zam", json={"target": target})).json()
    assert conn["routes"] == []
    assert conn["warnings"][0]["code"] == "connector.unrouted"


async def test_mapowanie_bledow_tylko_do_istniejacych_bledow(client: AsyncClient) -> None:
    body = connector(
        exposed_op={"errors": [{"id": "b404", "name": "Brak", "status": 404}]},
        target_op={"errors": [{"id": "c404", "name": "Not found", "status": "404"}]},
        route={
            "errors": [
                {"source": "c404", "target": "b404", "retry": {"count": 50}},
                {"source": "timeout", "target": ""},
                {"source": "brak", "target": "b404"},
                {"source": "c404", "target": "brak"},
            ]
        },
    )
    conn = await _create(client, body)
    errors = conn["routes"][0]["errors"]
    assert [(e["source"], e["target"]) for e in errors] == [("c404", "b404"), ("timeout", "")]
    assert errors[0]["retry"] == {"count": 10, "backoff_ms": 0}
    bad = connector(target_op={"errors": [{"status": "abc"}]})
    resp = await client.post("/api/connectors", json={**bad, "slug": "x"})
    assert resp.status_code == 400


async def test_poswiadczenie_musi_istniec_i_blokuje_usuniecie(client: AsyncClient) -> None:
    resp = await client.post("/api/connectors", json=connector(credential_id="brak"))
    assert any(
        i.startswith("target.systems[0].credential_id") for i in resp.json()["error"]["issues"]
    )
    cred = (
        await client.post(
            "/api/credentials", json={"name": "Bank", "kind": "bearer", "secret": {"token": "t"}}
        )
    ).json()
    await _create(client, connector(credential_id=cred["id"]))
    assert (await client.delete(f"/api/credentials/{cred['id']}")).status_code == 409
    assert (await client.get(f"/api/credentials/{cred['id']}")).json()["used_by"] == ["łącznik zam"]


async def test_adresy_operacji(client: AsyncClient) -> None:
    body = connector(
        exposed={"auth": {"header": "x-key", "expected": "k1"}},
        exposed_op={"method": "GET", "path": "/orders/{id}"},
    )
    body["exposed"]["services"].append(
        {"slug": "ws", "kind": "soap", "operations": [{"id": "s1", "operation": "Get"}]}
    )
    await _create(client, body)
    contract = (await client.get("/api/connectors/zam/contract")).json()
    rest = contract["operations"][EX_OP]
    assert rest["url"].endswith("/connect/zam/api/orders/{id}") and rest["method"] == "GET"
    assert rest["auth"] == {"header": "x-key", "value": "k1"}
    assert contract["operations"]["s1"]["url"].endswith("/connect-soap/zam/ws")


async def test_plan_mappingu_i_ostrzezenia(client: AsyncClient) -> None:
    body = connector(
        exposed_op={"path": "/orders/{nr}", "request": {"pozycje": [{"sku": "a"}]}},
        target_op={
            "path": "/o/{id}",
            "request": {"items": [{"code": "x"}]},
            "response": {"ok": True},
        },
    )
    conn = await _create(client, body)
    assert any(
        w["mapping"] == "request_mapping" and w["path"] == "path.id" for w in conn["warnings"]
    )
    plan = (await client.get(f"/api/connectors/zam/mapping/{EX_OP}/zadanie")).json()
    source = plan["sources"][0]
    assert source["prefix"] == "request"
    assert set(source["schema"]["properties"]) == {"body", "path"}
    assert plan["target"]["required"] == ["path"]
    resp = await client.get(f"/api/connectors/zam/mapping/{EX_OP}/odpowiedz")
    assert resp.json()["sources"][0]["prefix"] == "response.body"
    assert (
        await client.get(f"/api/connectors/zam/mapping/{EX_OP}/blad?index=0")
    ).status_code == 404
    assert (await client.get(f"/api/connectors/zam/mapping/{TG_OP}/zadanie")).status_code == 404
