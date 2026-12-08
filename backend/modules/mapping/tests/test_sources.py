"""R19b: schematy do mappingu z definicji (OpenAPI, WSDL, AsyncAPI), endpointów, obiektów i próbek."""

from pathlib import Path

from httpx import AsyncClient

SAMPLES = Path(__file__).resolve().parents[2] / "openapi" / "tests" / "samples"


def _paths(tree: list[dict]) -> set[str]:
    out: set[str] = set()
    for node in tree:
        out.add(node["path"])
        out |= _paths(node["children"])
    return out


def _sample(name: str) -> str:
    return (SAMPLES / name).read_text(encoding="utf-8")


async def test_openapi_zadanie_i_odpowiedzi_200_i_4xx(client: AsyncClient) -> None:
    definition = _sample("petstore-openapi3.yaml")
    ops = (await client.post("/api/mapping/operations", json={"definition": definition})).json()
    assert {"id": "POST /pets", "kind": "rest", "method": "POST", "path": "/pets"}.items() <= next(
        o for o in ops if o["id"] == "POST /pets"
    ).items()
    resp = await client.post(
        "/api/mapping/schema/from-definition",
        json={"definition": definition, "operation": "POST /pets"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "name" in _paths(body["request"]["tree"])
    assert {"201", "400"} <= set(body["responses"])
    assert _paths(body["responses"]["201"]["tree"]) >= {"id", "name"}
    assert body["responses"]["400"]["tree"], "odpowiedź błędu ma drzewo"
    resp = await client.post(
        "/api/mapping/schema/from-definition",
        json={"definition": definition, "operation": "GET /pets/{petId}"},
    )
    body = resp.json()
    assert "path.petId" in _paths(body["parameters"]["tree"])
    assert "404" in body["responses"]


async def test_swagger2_zadanie_z_parametru_body(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/mapping/schema/from-definition",
        json={"definition": _sample("orders-swagger2.json"), "operation": "POST /orders"},
    )
    body = resp.json()
    assert body["request"]["tree"]
    assert body["responses"]["201"]["tree"]


async def test_wsdl_zadanie_odpowiedz_i_fault(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/mapping/schema/from-definition",
        json={"definition": _sample("bank-wsdl11.xml"), "operation": "OtworzRachunek"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["operation"]["kind"] == "soap"
    assert body["request"]["tree"]
    assert body["responses"]["200"]["tree"]
    assert {"faultcode", "faultstring"} <= _paths(body["responses"]["500"]["tree"])


async def test_asyncapi_payload_kanalu(client: AsyncClient) -> None:
    definition = _sample("users-asyncapi2-kafka.yaml")
    ops = (await client.post("/api/mapping/operations", json={"definition": definition})).json()
    assert ops[0]["kind"] == "kafka"
    resp = await client.post(
        "/api/mapping/schema/from-definition",
        json={"definition": definition, "operation": ops[0]["id"]},
    )
    assert resp.json()["request"]["tree"]


async def test_nieznana_operacja_to_404(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/mapping/schema/from-definition",
        json={"definition": _sample("petstore-openapi3.yaml"), "operation": "GET /nope"},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "mapping.unknown_operation"


async def test_endpoint_i_obiekt_freerest(client: AsyncClient) -> None:
    assert (await client.post("/api/packages/klienty/install")).status_code == 200
    eps = (await client.get("/api/systems/klienty/services")).json()
    service_id = eps[0]["id"]
    endpoints = (await client.get(f"/api/services/{service_id}/endpoints")).json()
    post = next(e for e in endpoints if e["method"] == "POST" and e["path"] == "/customers")
    body = (await client.get(f"/api/mapping/schema/from-endpoint/{post['id']}")).json()
    assert {"firstName", "lastName", "pesel"} <= _paths(body["request"]["tree"])
    assert {"id", "status"} <= _paths(body["responses"]["201"]["tree"])
    obj = (await client.get("/api/mapping/schema/from-object/klient")).json()
    nodes = {n["path"]: n for n in obj["tree"]}
    assert nodes["imie"]["required"] is True
    assert nodes["pesel"]["masked"] is True


async def test_probka_json_i_koperta_soap(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/mapping/schema/from-sample", json={"sample": '{"Id": 1, "Items": [{"Sku": "A"}]}'}
    )
    assert _paths(resp.json()["tree"]) == {"Id", "Items", "Items[].Sku"}
    envelope = (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
        "<soapenv:Body><OpenAccount><Customer><Name>Jan</Name></Customer>"
        "<Tag>a</Tag><Tag>b</Tag></OpenAccount></soapenv:Body></soapenv:Envelope>"
    )
    resp = await client.post("/api/mapping/schema/from-sample", json={"sample": envelope})
    assert _paths(resp.json()["tree"]) == {"Customer", "Customer.Name", "Tag"}
    resp = await client.post("/api/mapping/schema/from-sample", json={"sample": "nie json"})
    assert resp.status_code == 400


async def test_podglad_wyniku_i_problemow(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/mapping/preview",
        json={
            "rules": [{"target": "first_name", "source": "request.body.FirstName"}],
            "input": {"request": {"body": {"FirstName": "Jan"}}},
            "target_schema": {
                "type": "object",
                "required": ["first_name", "pesel"],
                "properties": {"first_name": {"type": "string"}, "pesel": {"type": "string"}},
            },
        },
    )
    body = resp.json()
    assert body["result"] == {"first_name": "Jan"}
    assert [i["path"] for i in body["issues"]] == ["pesel"]
    resp = await client.post(
        "/api/mapping/preview",
        json={
            "rules": [
                {"target": "n", "source": "request.body.X", "transform": [{"name": "to_number"}]}
            ],
            "input": {"request": {"body": {"X": "abc"}}},
        },
    )
    assert resp.json()["issues"][0]["code"] == "mapping.failed"
    names = {t["name"] for t in (await client.get("/api/mapping/transforms")).json()}
    assert "lookup" in names


async def test_drzewo_ze_schematu(client: AsyncClient) -> None:
    schema = {
        "type": "object",
        "required": ["a"],
        "properties": {
            "a": {"type": "string"},
            "l": {
                "type": "array",
                "items": {"type": "object", "properties": {"x": {"type": "integer"}}},
            },
        },
    }
    tree = (await client.post("/api/mapping/tree", json={"schema": schema})).json()
    assert _paths(tree) == {"a", "l", "l[].x"}
    assert (await client.post("/api/mapping/tree", json={"schema": None})).json() == []
