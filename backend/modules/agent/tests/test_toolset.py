"""Zestaw narzędzi: pokrywa całe API i działa przez MCP z przepustką."""

import json
import re
import warnings

import pytest

from modules.agent import grants
from modules.agent.toolset import ALL, GROUPS
from tests.mcp_client import connect

# trasy celowo bez narzędzia → dlaczego
EXCLUDED = {
    "GET /api/about": "wersja dla stopki",
    "GET /api/health": "sonda",
    "GET /api/live/stream": "strumień dla UI, agent ma historię",
    "GET /api/objects/folder-counts": "liczniki drzewa w UI",
    "GET /api/queues/{}/messages/count": "licznik stronicowania",
    "GET /api/topics/{}/events/count": "licznik stronicowania",
    "GET /api/credentials/{}": "lista zwraca to samo",
    "GET /api/mapping/schema/from-endpoint/{}": "pomoc edytora mappingu",
    "GET /api/mapping/schema/from-object/{}": "pomoc edytora mappingu",
    "POST /api/mapping/operations": "pomoc edytora mappingu",
    "POST /api/mapping/schema/from-definition": "pomoc edytora mappingu",
    "POST /api/mapping/schema/from-sample": "pomoc edytora mappingu",
    "POST /api/mapping/tree": "pomoc edytora mappingu",
    "GET /api/objects/{}/records": "list_records",
    "POST /api/objects/{}/records": "create_records",
    "POST /api/openapi/import": "import_definition",
    "POST /api/openapi/preview": "podgląd importu",
    "POST /api/packages/import": "import_package",
}


def _norm(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


async def test_every_api_route_has_a_tool(client) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        paths = client._transport.app.openapi()["paths"]
    routes = {
        f"{method.upper()} {_norm(path)}"
        for path, methods in paths.items()
        for method in methods
        if path.startswith("/api/") and not path.startswith("/api/agent/")
    }
    covered = {f"{t.method} {_norm(t.path)}" for t in ALL if t.path}
    assert routes - covered - set(EXCLUDED) == set(), "dodaj narzędzie albo wyjątek z powodem"
    assert covered - routes == set(), "narzędzie do nieistniejącej trasy"
    assert set(EXCLUDED) <= routes


def test_tools_are_well_formed() -> None:
    assert len(ALL) < 128  # limit liczby narzędzi w API zgodnych z OpenAI
    assert len({t.name for t in ALL}) == len(ALL)
    for tool in ALL:
        assert re.fullmatch(r"[a-z_]{1,50}", tool.name), tool.name
        assert tool.description, tool.name
        assert tool.group in {*GROUPS, "common"}, tool.name
        assert (tool.handler is None) == bool(tool.path), tool.name
        declared = {*tool.path_params, *tool.required, *tool.query, *tool.secret}
        assert declared | ({tool.body} - {""}) <= set(tool.props), tool.name
        json.dumps(tool.input_schema())


def _headers(tmp_path, groups=tuple(GROUPS)) -> dict[str, str]:
    return {"Authorization": f"Bearer {grants.issue(grants.Grant('r', groups, tmp_path))}"}


def _data(result) -> object:
    return json.loads(result.content[0].text)


async def test_without_grant_401(client) -> None:
    for headers in ({}, {"Authorization": "Bearer zly"}):
        assert (await client.post("/mcp/agent", json={}, headers=headers)).status_code == 401


async def test_builds_and_removes_a_mock(client, tmp_path) -> None:
    async with connect(client, "/mcp/agent", _headers(tmp_path)) as mcp:
        assert len((await mcp.list_tools()).tools) == len(ALL)
        fields = [{"key": "nazwa", "label": "Nazwa", "required": True}]
        made = await mcp.call_tool(
            "create_object", {"key": "klient", "name": "Klient", "fields": fields}
        )
        assert not made.is_error, made.content[0].text
        (tmp_path / "k.csv").write_text("Nazwa;Inne\nAla;1\nOla;2\n", encoding="utf-8")
        loaded = await mcp.call_tool(
            "create_records",
            {"object_key": "klient", "file": "k.csv", "columns": {"Nazwa": "nazwa"}},
        )
        assert _data(loaded)["created"] == 2
        assert (
            "Ala" in (await mcp.call_tool("list_records", {"object_key": "klient"})).content[0].text
        )
        gone = await mcp.call_tool("delete_object", {"object_id": _data(made)["id"]})
        assert not gone.is_error, gone.content[0].text
    assert (await client.get("/api/objects")).json() == []


async def test_errors_come_back_as_results(client, tmp_path) -> None:
    async with connect(client, "/mcp/agent", _headers(tmp_path)) as mcp:
        bad = await mcp.call_tool("create_object", {"zle": 1})
        assert bad.is_error
        assert "nieznane pole" in bad.content[0].text
        missing = await mcp.call_tool("read_attachment", {"name": "../../freerest.db"})
        assert missing.is_error
        assert "agent.no_file" in missing.content[0].text


async def test_disabled_group_is_not_available(client, tmp_path) -> None:
    async with connect(client, "/mcp/agent", _headers(tmp_path, ("objects",))) as mcp:
        names = {t.name for t in (await mcp.list_tools()).tools}
        assert "create_object" in names
        assert "describe_format" in names
        assert "create_system" not in names
        with pytest.raises(Exception, match="Nie ma narzędzia"):
            await mcp.call_tool("create_system", {"name": "X"})
