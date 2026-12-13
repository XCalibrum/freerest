"""Serwer MCP łącznika. C = mock `klienty` freerest (wywołania wychodzące idą przez ASGI)."""

from typing import Any

import pytest
from httpx import AsyncClient

from app.core import outbound
from tests.mcp_client import connect

URL = "/mcp/connector/crm"
KEY = {"x-crm-key": "sf-123"}
REST_TOOL = "klient_post_customers"
ARGS = {"body": {"FirstName": "Jan", "LastName": "Kowalski", "Pesel__c": "90010112345"}}
DUP = {"error": {"code": "customer.duplicate", "message": "Klient już istnieje."}}
XSL = (
    '<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">'
    '<xsl:template match="/*"><body>'
    "<firstName><xsl:value-of select=\"*[local-name()='FirstName']\"/></firstName>"
    "<lastName><xsl:value-of select=\"*[local-name()='LastName']\"/></lastName>"
    "<pesel><xsl:value-of select=\"*[local-name()='Pesel__c']\"/></pesel>"
    "</body></xsl:template></xsl:stylesheet>"
)
MAPPING = [
    {"target": "body.firstName", "source": "request.body.FirstName"},
    {"target": "body.lastName", "source": "request.body.LastName"},
    {"target": "body.pesel", "source": "request.body.Pesel__c"},
]
RESPONSE = [{"target": "Id", "source": "response.body.id"}]
ERRORS = [{"id": "dup", "name": "Duplikat", "status": 409, "body": DUP}]


def _route(exposed: str, **extra: Any) -> dict[str, Any]:
    return {
        "exposed_op": exposed,
        "target_op": "bank-create",
        "response_mapping": RESPONSE,
        "errors": [{"source": "c409", "target": "dup"}],
        **extra,
    }


def _service(slug: str, kind: str, op: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"slug": slug, "kind": kind, "operations": [{"errors": ERRORS, **op}], **extra}


CRM = {
    "name": "CRM",
    "slug": "crm",
    "mcp_enabled": True,
    "exposed": {
        "services": [
            _service(
                "klient",
                "rest",
                {
                    "id": "create",
                    "method": "POST",
                    "path": "/customers",
                    "request": ARGS["body"],
                    "masked": ["Pesel__c"],
                },
                auth={"header": "X-Crm-Key", "expected": "sf-123"},
            ),
            _service("ws", "soap", {"id": "soap-create", "operation": "CreateCustomer"}),
            _service("kolejka", "rabbit", {"id": "queued", "queue": "crm-in"}),
            _service("luzem", "rest", {"id": "unrouted", "method": "GET", "path": "/nic"}),
        ]
    },
    "target": {
        "services": [
            {
                "slug": "bank",
                "kind": "rest",
                "base_url": "http://freerest.local/mock/klienty/klienty",
                "headers": {"x-api-key": "klienty-klucz"},
                "operations": [
                    {
                        "id": "bank-create",
                        "method": "POST",
                        "path": "/customers",
                        "errors": [{"id": "c409", "status": "409"}],
                    }
                ],
            }
        ]
    },
    "routes": [
        _route("create", request_mapping=MAPPING),
        _route("soap-create", request_xslt={"name": "r.xsl", "content": XSL}),
        _route("queued", request_mapping=MAPPING),
    ],
}


@pytest.fixture
async def crm(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> AsyncClient:
    assert (await client.post("/api/packages/klienty/install")).status_code == 200
    monkeypatch.setattr(outbound, "transport", client._transport)
    assert (await client.post("/api/queues", json={"slug": "crm-in"})).status_code == 200
    resp = await client.post("/api/connectors", json=CRM)
    assert resp.status_code == 201, resp.text
    return client


async def test_narzedzia_tylko_z_polaczonych_operacji(crm: AsyncClient) -> None:
    async with connect(crm, URL) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    assert set(tools) == {REST_TOOL, "ws_CreateCustomer", "kolejka_crm-in"}
    body = tools[REST_TOOL].input_schema["properties"]["body"]
    assert set(body["properties"]) == {"FirstName", "LastName", "Pesel__c"}
    assert (await crm.get("/api/mcp/connector/crm")).json()["headers"] == [
        {"name": "X-Crm-Key", "values": ["sf-123"]}
    ]


async def test_rest_mapping_blad_i_przebieg(crm: AsyncClient) -> None:
    async with connect(crm, URL, KEY) as mcp:
        ok = await mcp.call_tool(REST_TOOL, ARGS)
        again = await mcp.call_tool(REST_TOOL, ARGS)
    assert ok.is_error is False and ok.structured_content["body"]["Id"]
    assert again.is_error is True
    assert again.structured_content == {"status": 409, "body": DUP}
    runs = (await crm.get("/api/connectors/crm/runs")).json()
    assert {r["source"] for r in runs} == {"mcp"}
    assert "90010112345" not in str(runs) and "sf-123" not in str(runs)
    activity = (await crm.get("/api/systems/crm/activity")).json()
    assert {a["status"] for a in activity if a["kind"] == "mcp"} == {201, 409}


async def test_bez_naglowka_401(crm: AsyncClient) -> None:
    async with connect(crm, URL) as mcp:
        result = await mcp.call_tool(REST_TOOL, ARGS)
    assert result.is_error is True and result.structured_content["status"] == 401


async def test_soap_z_xslt_na_zadaniu(crm: AsyncClient) -> None:
    async with connect(crm, URL) as mcp:
        result = await mcp.call_tool("ws_CreateCustomer", ARGS)
    assert result.is_error is False, result.content
    assert result.structured_content["body"]["Id"]


async def test_wejscie_kolejka(crm: AsyncClient) -> None:
    async with connect(crm, URL) as mcp:
        result = await mcp.call_tool("kolejka_crm-in", {"payload": ARGS["body"]})
    assert result.is_error is False and result.structured_content["body"]["messageId"]
    runs = (await crm.get("/api/connectors/crm/runs?operation=queued")).json()
    assert [(r["source"], r["status"]) for r in runs] == [("rabbit", "ok")]


async def test_wylaczony_lacznik_i_wylaczone_mcp(crm: AsyncClient) -> None:
    await crm.patch("/api/connectors/crm", json={"enabled": False})
    assert (await crm.post(URL, json={})).status_code == 404
    await crm.patch("/api/connectors/crm", json={"enabled": True, "mcp_enabled": False})
    assert (await crm.post(URL, json={})).status_code == 404
    assert (await crm.post("/mcp/connector/brak", json={})).status_code == 404


async def test_kopia_nie_wystawia_sie_sama(crm: AsyncClient) -> None:
    copy = (await crm.post("/api/connectors/crm/duplicate")).json()
    assert copy["mcp_enabled"] is False


async def test_wylaczona_usluga_lacznika(crm: AsyncClient) -> None:
    groups = (await crm.get("/api/mcp/connector/crm")).json()["groups"]
    rest = next(g["key"] for g in groups if g["label"] == "klient")
    await crm.patch("/api/connectors/crm", json={"mcp_excluded": [rest]})
    async with connect(crm, URL) as mcp:
        names = {t.name for t in (await mcp.list_tools()).tools}
    assert names == {"ws_CreateCustomer", "kolejka_crm-in"}
    copy = (await crm.post("/api/connectors/crm/duplicate")).json()
    assert copy["mcp_excluded"] == [rest]


async def test_opis_operacji_w_narzedziu(crm: AsyncClient) -> None:
    exposed = (await crm.get("/api/connectors/crm")).json()["exposed"]
    exposed["services"][0]["operations"][0]["description"] = "Zakłada klienta w banku."
    saved = await crm.patch("/api/connectors/crm", json={"exposed": exposed})
    assert saved.status_code == 200, saved.text
    async with connect(crm, URL) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    assert "Zakłada klienta w banku" in tools[REST_TOOL].description
