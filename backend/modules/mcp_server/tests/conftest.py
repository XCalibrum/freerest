"""System testowy „kamienica”: REST z auth, SOAP, temat z DLT i kolejka z DLQ."""

from typing import Any

import pytest
from httpx import AsyncClient


async def add_endpoint(client: AsyncClient, service_id: str, body: dict[str, Any]) -> None:
    resp = await client.post(f"/api/services/{service_id}/endpoints", json=body)
    assert resp.status_code == 200, resp.text


@pytest.fixture
async def house(client: AsyncClient) -> dict[str, Any]:
    await client.post("/api/systems", json={"name": "Kamienica"})
    rest = (
        await client.post(
            "/api/systems/kamienica/services",
            json={"slug": "domofon", "type": "rest", "description": "Rozmowa z domofonem"},
        )
    ).json()
    await add_endpoint(
        client,
        rest["id"],
        {
            "method": "POST",
            "path": "/flats/{flat}/calls",
            "spec": {
                "summary": "Zadzwoń do mieszkania",
                "auth": {"header": "X-Key", "expected": "klucz-1"},
                "params": [
                    {"name": "x-key", "in": "header", "required": True},
                    {"name": "urgent", "in": "query"},
                    {"name": "caller", "in": "body", "required": True},
                ],
                "success": {
                    "status": 201,
                    "body": {"flat": "{{request.path.flat}}", "caller": "{{request.body.caller}}"},
                },
            },
        },
    )
    soap = (
        await client.post("/api/systems/kamienica/services", json={"slug": "brama", "type": "soap"})
    ).json()
    await add_endpoint(
        client,
        soap["id"],
        {
            "method": "POST",
            "path": "Otworz",
            "spec": {"success": {"status": 200, "body": {"gate": "{{request.body.gate}}"}}},
        },
    )
    resp = await client.post(
        "/api/topics",
        json={"slug": "windy", "system": "kamienica", "config": {"dead_letter": True}},
    )
    assert resp.status_code == 200, resp.text
    queue = (
        await client.post("/api/queues", json={"slug": "domofon-log", "system": "kamienica"})
    ).json()
    assert (await client.post(f"/api/queues/{queue['id']}/dlq")).status_code == 200
    return {"rest": rest, "soap": soap, "queue": queue}
