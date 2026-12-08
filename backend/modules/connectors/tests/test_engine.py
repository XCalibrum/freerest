"""Potok operacji łącznika na transporcie-atrapie: mappingi, parametry ścieżki, błędy C → błędy B, ponowienia."""

import json
from typing import Any

import pytest
from httpx import AsyncClient

from modules.connectors.tests.helpers import EX_OP, TG_OP, connector
from modules.connectors.transports import TargetResult
from modules.connectors.transports.registry import TRANSPORTS


class Fake:
    """Transport C: kolejne wyniki z listy, zapamiętuje konfigurację, payloady i kontekst."""

    def __init__(self, *results: TargetResult) -> None:
        self.results = list(results)
        self.calls: list[tuple[dict, Any, dict]] = []

    async def call(self, target, payload, cred, timeout, ctx=None) -> TargetResult:
        self.calls.append((target, payload, ctx or {}))
        res = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        res.request = {"headers": {"Authorization": "***"}, "body": payload}
        return res


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch):
    def install(*results: TargetResult) -> Fake:
        f = Fake(*results)
        for kind in ("rest", "soap"):
            monkeypatch.setitem(TRANSPORTS, kind, f)
        return f

    return install


ROUTE = {
    "request_mapping": [
        {
            "target": "body.firstName",
            "source": "request.body.FirstName",
            "transform": [{"name": "trim"}],
        },
        {"target": "path.id", "source": "request.path.nr"},
    ],
    "response_mapping": [{"target": "Status", "source": "response.body.status"}],
    "errors": [
        {"source": "c404", "target": "b404"},
        {"source": "c503", "target": "b502", "retry": {"count": 2}},
        {"source": "timeout", "target": "b502"},
    ],
}
BODY = connector(
    exposed_op={
        "path": "/customers/{nr}",
        "errors": [
            {
                "id": "b404",
                "status": 404,
                "body": {
                    "error": {"code": "customer.not_found", "message": "Nie ma {{request.path.nr}}"}
                },
            },
            {"id": "b502", "status": 502},
        ],
    },
    target_op={
        "path": "/c/{id}",
        "errors": [{"id": "c404", "status": "404"}, {"id": "c503", "status": "5xx"}],
    },
    route=ROUTE,
)


async def _test(client: AsyncClient, body: Any = None, path: dict | None = None) -> dict:
    resp = await client.post(
        f"/api/connectors/zam/test/{EX_OP}", json={"body": body, "path": path or {"nr": "7"}}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_sukces_z_mappingiem_i_parametrem_sciezki(client: AsyncClient, fake) -> None:
    f = fake(TargetResult("ok", 201, body={"status": "aktywny"}))
    await client.post("/api/connectors", json=BODY)
    out = await _test(client, {"FirstName": " Jan "})
    assert out["status"] == 201 and out["body"] == {"Status": "aktywny"}
    target, payload, ctx = f.calls[0]
    assert payload == {"firstName": "Jan"}
    assert target["path"] == "/c/{{target.path.id}}" and ctx["target"]["path"] == {"id": "7"}
    runs = (await client.get(f"/api/connectors/zam/runs?operation={EX_OP}")).json()
    assert runs[0]["operation"] == EX_OP and runs[0]["source"] == "test"


async def test_bez_regul_cialo_i_parametry_przechodza(client: AsyncClient, fake) -> None:
    f = fake(TargetResult("ok", 200, body={"a": 1}))
    await client.post("/api/connectors", json=connector())
    out = await _test(client, {"x": 1}, {"id": "5"})
    assert out["body"] == {"a": 1}
    assert f.calls[0][1] == {"x": 1} and f.calls[0][2]["target"]["path"] == {"id": "5"}


async def test_404_c_mapowany_na_blad_b_z_przykladu(client: AsyncClient, fake) -> None:
    fake(TargetResult("http_error", 404, body={"code": "NF"}))
    await client.post("/api/connectors", json=BODY)
    out = await _test(client, {"FirstName": "A"}, {"nr": "x9"})
    assert out["status"] == 404
    assert out["body"] == {"error": {"code": "customer.not_found", "message": "Nie ma x9"}}
    step = next(s for s in out["steps"] if s["step"] == "error_mapping")
    assert step == {"step": "error_mapping", "source": "c404", "target": "b404"}


async def test_blad_z_regulami_mappingu(client: AsyncClient, fake) -> None:
    fake(TargetResult("http_error", 404, body={"code": "NF-1"}))
    body = json.loads(json.dumps(BODY))
    body["routes"][0]["errors"][0]["mapping"] = [
        {"target": "kod", "source": "error.body.code"},
        {"target": "status", "source": "error.status"},
    ]
    await client.post("/api/connectors", json=body)
    out = await _test(client, {})
    assert out["status"] == 404 and out["body"] == {"kod": "NF-1", "status": 404}


async def test_ponowienia_5xx_potem_sukces(client: AsyncClient, fake) -> None:
    f = fake(
        TargetResult("http_error", 503),
        TargetResult("http_error", 503),
        TargetResult("ok", 200, body={"status": "ok"}),
    )
    await client.post("/api/connectors", json=BODY)
    out = await _test(client, {})
    assert out["status"] == 200 and len(f.calls) == 3


async def test_techniczne_i_niezmapowane_bledy(client: AsyncClient, fake) -> None:
    fake(TargetResult("timeout"))
    await client.post("/api/connectors", json=BODY)
    out = await _test(client, {})
    assert out["status"] == 502 and out["body"]["error"]["code"] == "connector.timeout"
    fake(TargetResult("connection"))
    out = await _test(client, {})
    assert out["status"] == 502 and out["body"]["error"]["code"] == "connector.unreachable"
    fake(TargetResult("http_error", 418))
    out = await _test(client, {})
    assert out["status"] == 502 and out["body"]["error"]["code"] == "connector.upstream_error"


async def test_soap_fault_po_kodzie(client: AsyncClient, fake) -> None:
    fake(TargetResult("soap_fault", 500, fault={"code": "Client.Invalid"}))
    body = connector(
        exposed_op={"errors": [{"id": "b422", "status": 422, "body": {"e": "zły"}}]},
        target={"kind": "soap", "url": "http://c.local/ws"},
        target_op={
            "operation": "Create",
            "errors": [{"id": "f", "status": "", "fault_code": "Client.Invalid"}],
        },
        route={"errors": [{"source": "f", "target": "b422"}]},
    )
    await client.post("/api/connectors", json=body)
    out = await _test(client, {})
    assert out["status"] == 422 and out["body"] == {"e": "zły"}


async def test_wylaczony_i_bez_polaczenia(client: AsyncClient, fake) -> None:
    fake(TargetResult("ok", 200))
    body = connector()
    body["routes"] = []
    await client.post("/api/connectors", json=body)
    out = await _test(client, {})
    assert out["status"] == 501 and out["outcome"] == "no_route"
    await client.patch("/api/connectors/zam", json={"enabled": False})
    assert (await _test(client, {}))["status"] == 503


async def test_test_operacji_c(client: AsyncClient, fake) -> None:
    f = fake(TargetResult("ok", 200, body={"pong": True}))
    await client.post("/api/connectors", json=connector(target_op={"request": {"a": 1}}))
    resp = await client.post(f"/api/connectors/zam/test-target/{TG_OP}", json={})
    assert resp.status_code == 200 and resp.json()["body"] == {"pong": True}
    assert f.calls[0][1] == {"a": 1}
