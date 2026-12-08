"""Serwer MCP systemu klientem z SDK: lista, wywołania, auth, awarie, kanały, log i `Origin`."""

from typing import Any

import pytest
from httpx import AsyncClient
from mcp.shared.exceptions import MCPError

from modules.mcp_server.tests.mcp_client import connect

URL = "/mcp/system/kamienica"
CALL = "domofon_post_flats_flat_calls"
KEY = {"X-Key": "klucz-1"}
ARGS = {"flat": "7", "body": {"caller": "kurier"}}


@pytest.fixture
async def live(client: AsyncClient, house: dict[str, Any]) -> dict[str, Any]:
    await client.put("/api/systems/kamienica", json={"mcp_enabled": True})
    return house


async def test_wylaczony_i_nieznany_daja_404(client: AsyncClient, house: dict[str, Any]) -> None:
    resp = await client.post(URL, json={})
    assert (resp.status_code, resp.json()["error"]["code"]) == (404, "mcp.disabled")
    assert (await client.post("/mcp/system/brak", json={})).status_code == 404
    assert (await client.post("/mcp/inne/kamienica", json={})).status_code == 404


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_lista_i_wywolanie_rest(client: AsyncClient, live: dict[str, Any], mode: str) -> None:
    async with connect(client, URL, KEY, mode) as mcp:
        names = {t.name for t in (await mcp.list_tools()).tools}
        result = await mcp.call_tool(CALL, ARGS)
        listed = str((await mcp.list_tools()).tools)
    assert "klucz-1" not in listed  # wartość nagłówka nie trafia do modelu
    assert names == {CALL, "brama_Otworz", "publish_windy", "send_domofon-log"}
    assert result.is_error is False
    assert result.structured_content == {
        "status": 201,
        "body": {"flat": "7", "caller": "kurier"},
    }


async def test_brak_i_zly_naglowek_to_blad_narzedzia(
    client: AsyncClient, live: dict[str, Any]
) -> None:
    for headers in ({}, {"X-Key": "zly"}):
        async with connect(client, URL, headers) as mcp:
            result = await mcp.call_tool(CALL, ARGS)
        assert result.is_error is True
        assert result.structured_content["status"] in (400, 401)


async def test_soap(client: AsyncClient, live: dict[str, Any]) -> None:
    async with connect(client, URL) as mcp:
        result = await mcp.call_tool("brama_Otworz", {"body": {"gate": "wschod"}})
    assert result.structured_content == {"status": 200, "body": {"gate": "wschod"}}


@pytest.mark.parametrize(("mode", "status"), [("unavailable", 503), ("reset", 0)])
async def test_awaria_to_blad_narzedzia(
    client: AsyncClient, live: dict[str, Any], mode: str, status: int
) -> None:
    for service in (live["rest"], live["soap"]):
        await client.put(f"/api/services/{service['id']}/fault", json={"fault_mode": mode})
    async with connect(client, URL, KEY) as mcp:
        rest = await mcp.call_tool(CALL, ARGS)
        soap = await mcp.call_tool("brama_Otworz", {"body": {}})
    assert (rest.is_error, rest.structured_content["status"]) == (True, status)
    assert (soap.is_error, soap.structured_content["status"]) == (True, status)


async def test_publikacja_na_temat_i_kolejke(client: AsyncClient, live: dict[str, Any]) -> None:
    async with connect(client, URL) as mcp:
        event = await mcp.call_tool("publish_windy", {"payload": {"floor": 2}, "key": "a"})
        message = await mcp.call_tool("send_domofon-log", {"payload": {"floor": 3}})
        bad = await mcp.call_tool("publish_windy", {"payload": "tekst"})
    body = event.structured_content["body"]
    assert (body["state"], body["offset"]) == ("ok", 0)
    assert message.structured_content["body"]["messageId"]
    assert bad.is_error is True
    events = (await client.get("/api/topics/windy/events")).json()
    assert [(e["payload"], e["source"]) for e in events] == [({"floor": 2}, "mcp")]
    messages = (await client.get("/api/queues/domofon-log/messages")).json()
    assert [m["source"] for m in messages] == ["mcp"]
    activity = (await client.get("/api/systems/kamienica/activity")).json()
    calls = {(a["target"], a["status"]) for a in activity if a["kind"] == "mcp"}
    assert calls == {("publish_windy", 200), ("send_domofon-log", 200), ("publish_windy", 400)}


async def test_niedostepny_temat(client: AsyncClient, live: dict[str, Any]) -> None:
    resp = await client.put("/api/topics/windy/config", json={"state": "unavailable"})
    assert resp.status_code == 200, resp.text
    async with connect(client, URL) as mcp:
        result = await mcp.call_tool("publish_windy", {"payload": {}})
    assert result.is_error is True
    assert result.structured_content["body"]["error"]["code"] == "events.unavailable"


async def test_nieznane_narzedzie_to_blad_protokolu(
    client: AsyncClient, live: dict[str, Any]
) -> None:
    async with connect(client, URL) as mcp:
        with pytest.raises(MCPError):
            await mcp.call_tool("brak", {})


async def test_obcy_origin_odrzucony(client: AsyncClient, live: dict[str, Any]) -> None:
    resp = await client.post(URL, json={}, headers={"Origin": "http://zly.example"})
    assert (resp.status_code, resp.json()["error"]["code"]) == (403, "mcp.origin_denied")
    ok = await client.post(URL, json={}, headers={"Origin": "http://localhost:5190"})
    assert ok.status_code != 403
    assert (await client.get(URL)).status_code == 405


async def test_opis_dla_ui(client: AsyncClient, house: dict[str, Any]) -> None:
    data = (await client.get("/api/mcp/system/kamienica")).json()
    assert data["enabled"] is False
    assert data["url"].endswith("/mcp/system/kamienica")
    assert [len(g["tools"]) for g in data["groups"]] == [1, 1, 1, 1]
    assert data["headers"] == [{"name": "X-Key", "values": ["klucz-1"]}]


async def test_wylaczona_usluga_i_kanal_znikaja(client: AsyncClient, live: dict[str, Any]) -> None:
    excluded = ["service:domofon", "queue:domofon-log"]
    await client.put("/api/systems/kamienica", json={"mcp_excluded": excluded})
    async with connect(client, URL, KEY) as mcp:
        names = {t.name for t in (await mcp.list_tools()).tools}
        assert names == {"brama_Otworz", "publish_windy"}
        with pytest.raises(MCPError):
            await mcp.call_tool(CALL, ARGS)
    data = (await client.get("/api/mcp/system/kamienica")).json()
    assert {g["key"]: g["enabled"] for g in data["groups"]} == {
        "service:domofon": False,
        "service:brama": True,
        "topic:windy": True,
        "queue:domofon-log": False,
    }
    assert data["headers"] == []  # nagłówek potrzebował tylko wyłączony domofon
    # włączenie z powrotem: ta sama nazwa narzędzia
    await client.put("/api/systems/kamienica", json={"mcp_excluded": []})
    async with connect(client, URL, KEY) as mcp:
        assert CALL in {t.name for t in (await mcp.list_tools()).tools}
