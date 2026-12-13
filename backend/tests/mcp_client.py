"""Klient z SDK przez ASGI: ta sama aplikacja i baza co `client` z fixtures."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from httpx import AsyncClient
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def connect(
    client: AsyncClient,
    path: str,
    headers: dict[str, str] | None = None,
    mode: str = "auto",
) -> AsyncIterator[Client]:
    app = client._transport.app  # type: ignore[attr-defined]
    async with (
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), headers=headers) as http,
        Client(streamable_http_client(f"http://test{path}", http_client=http), mode=mode) as mcp,
    ):
        yield mcp
