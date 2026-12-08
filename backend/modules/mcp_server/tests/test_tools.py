"""Lista narzędzi z definicji systemu: źródła, nazwy, schematy."""

import re
from typing import Any

from httpx import AsyncClient

from app.core import db as dbmod
from modules.mcp_server import McpTool, system_tools
from modules.mcp_server.naming import clean, unique_names
from modules.systems import get_system


async def _tools(ref: str = "kamienica") -> dict[str, McpTool]:
    async with dbmod.holder.sessionmaker() as session:
        return {t.name: t for t in await system_tools(session, await get_system(session, ref))}


async def test_cztery_zrodla_bez_dlt_i_dlq(client: AsyncClient, house: dict[str, Any]) -> None:
    tools = await _tools()
    assert {name: t.kind for name, t in tools.items()} == {
        "domofon_post_flats_flat_calls": "rest",
        "brama_Otworz": "soap",
        "publish_windy": "topic",
        "send_domofon-log": "queue",
    }


async def test_schemat_rest_bez_naglowka_auth(client: AsyncClient, house: dict[str, Any]) -> None:
    tool = (await _tools())["domofon_post_flats_flat_calls"]
    props = tool.input_schema["properties"]
    assert set(props) == {"flat", "urgent", "body"}
    assert tool.input_schema["required"] == ["flat", "body"]
    assert props["body"]["required"] == ["caller"]
    assert tool.description.startswith("Zadzwoń do mieszkania. Rozmowa z domofonem. POST")


async def test_schemat_soap_i_kanalu(client: AsyncClient, house: dict[str, Any]) -> None:
    tools = await _tools()
    assert set(tools["brama_Otworz"].input_schema["properties"]["body"]["properties"]) == {"gate"}
    assert tools["publish_windy"].input_schema["required"] == ["payload"]
    assert "key" in tools["publish_windy"].input_schema["properties"]
    assert "key" not in tools["send_domofon-log"].input_schema["properties"]


async def test_wlaczenie_mcp_zapisuje_sie(client: AsyncClient) -> None:
    system = (await client.post("/api/systems", json={"name": "Kamienica"})).json()
    assert system["mcp_enabled"] is False
    await client.put("/api/systems/kamienica", json={"mcp_enabled": True})
    assert (await client.get("/api/systems/kamienica")).json()["mcp_enabled"] is True


def test_nazwy_tylko_bezpieczne_znaki_i_limit() -> None:
    assert clean("zgłoszenia", "get", "/łódź/{id}") == "zgloszenia_get_lodz_id"
    names = unique_names([("a" * 80, "x"), ("dup", "1"), ("dup", "2"), ("ok", "3")])
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", n) for n in names)
    assert len(set(names)) == 4 and names[3] == "ok"
    # stabilne i niezależne od kolejności definicji
    assert unique_names([("dup", "2"), ("dup", "1")]) == [names[2], names[1]]
