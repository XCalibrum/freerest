"""Akceptacja MCP (D41): agent łączy się przez sieć z prawdziwym serwerem, klientem z SDK.

Uruchomienie: `cd backend && .venv/Scripts/python -m pytest -m acceptance`.
"""

import asyncio
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
import pytest
import uvicorn
from httpx import AsyncClient
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client

from app.core import outbound

pytestmark = pytest.mark.acceptance

KLIENT = {"firstName": "Anna", "lastName": "Nowak", "pesel": "85050512345", "email": "a@x.pl"}


@pytest.fixture
async def served(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[str]:
    """Ta sama aplikacja co `client` na wolnym porcie. Paczki `klienty` i `integrator-demo`."""
    monkeypatch.setattr(outbound, "transport", client._transport)
    assert (await client.post("/api/packages/klienty/install")).status_code == 200
    secret = {"name": "Bank API (demo)", "kind": "bearer", "secret": {"token": "demo-bearer-42"}}
    assert (await client.post("/api/credentials", json=secret)).status_code == 201
    assert (await client.post("/api/packages/integrator-demo/install")).status_code == 200
    await client.put("/api/systems/klienty", json={"mcp_enabled": True})
    await client.patch("/api/connectors/crm", json={"mcp_enabled": True})

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    app = client._transport.app  # type: ignore[attr-defined]
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    while not server.started:
        await asyncio.sleep(0.02)
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    server.should_exit = True
    await task


@asynccontextmanager
async def _agent(url: str, headers: dict[str, str], mode: str) -> AsyncIterator[Client]:
    async with (
        httpx2.AsyncClient(headers=headers) as http,
        Client(streamable_http_client(url, http_client=http), mode=mode) as mcp,
    ):
        yield mcp


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_mcp_acceptance(client: AsyncClient, served: str, mode: str) -> None:
    key = {"x-api-key": "klienty-klucz"}
    async with _agent(f"{served}/mcp/system/klienty", key, mode) as mcp:
        names = {t.name for t in (await mcp.list_tools()).tools}
        assert {"klienty_post_customers", "send_klienty-komunikaty"} <= names
        created = await mcp.call_tool("klienty_post_customers", {"body": KLIENT})
        assert created.is_error is False, created.content
        record = created.structured_content["body"]["id"]
        got = await mcp.call_tool("klienty_get_customers_id", {"id": record})
        assert got.structured_content["status"] == 200
        dup = await mcp.call_tool("klienty_post_customers", {"body": KLIENT})
        assert dup.is_error is True and dup.structured_content["status"] == 409
        sent = await mcp.call_tool("send_klienty-komunikaty", {"payload": {"id": record}})
        assert sent.structured_content["body"]["messageId"]
    messages = (await client.get("/api/queues/klienty-komunikaty/messages")).json()
    assert "mcp" in {m["source"] for m in messages}

    salesforce = {"FirstName": "Jan", "LastName": "Kowalski", "Pesel__c": "90010112345"}
    async with _agent(f"{served}/mcp/connector/crm", {"x-crm-key": "sf-demo-123"}, mode) as mcp:
        result = await mcp.call_tool("klient_post_customers", {"body": salesforce})
    assert result.is_error is False, result.content
    assert result.structured_content["body"]["Status"] == "ACTIVE"
