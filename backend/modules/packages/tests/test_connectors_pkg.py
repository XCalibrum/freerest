"""Paczki: łączniki w eksporcie i imporcie (bez sekretów), paczka demo integratora."""

import json

from httpx import AsyncClient

COMPARED = (
    "slug",
    "name",
    "description",
    "folder",
    "enabled",
    "exposed",
    "target",
    "routes",
    "timeout_ms",
)


async def test_paczka_demo_bez_poswiadczenia_daje_wylaczone_laczniki(client: AsyncClient) -> None:
    resp = await client.post("/api/packages/integrator-demo/install")
    assert resp.status_code == 200, resp.text
    warnings = resp.json()["warnings"]
    assert len(warnings) == 1 and "Bank API (demo)" in warnings[0]
    conns = {c["slug"]: c for c in (await client.get("/api/connectors")).json()}
    assert set(conns) == {"crm"}
    assert conns["crm"]["enabled"] is False
    assert conns["crm"]["target"]["systems"][0]["credential_id"] == ""
    assert len(conns["crm"]["routes"]) == 2


async def test_eksport_bez_sekretu_i_round_trip(client: AsyncClient) -> None:
    secret = "TAJNY-bearer-987654"
    await client.post(
        "/api/credentials",
        json={"name": "Bank API (demo)", "kind": "bearer", "secret": {"token": secret}},
    )
    resp = await client.post("/api/packages/integrator-demo/install")
    assert resp.json()["warnings"] == []
    before = (await client.get("/api/connectors/crm")).json()
    assert before["enabled"] is True and before["target"]["systems"][0]["credential_id"]
    exported = (await client.get("/api/packages/connectors/crm/export")).json()
    text = json.dumps(exported)
    assert secret not in text
    assert "credential_id" not in text
    assert exported["connectors"][0]["target"]["systems"][0]["credential"] == {
        "name": "Bank API (demo)",
        "kind": "bearer",
    }
    assert (await client.delete("/api/connectors/crm")).status_code == 204
    resp = await client.post("/api/packages/import", json=exported)
    assert resp.status_code == 200, resp.text
    after = (await client.get("/api/connectors/crm")).json()
    assert {k: after[k] for k in COMPARED} == {k: before[k] for k in COMPARED}


async def test_mcp_enabled_lacznika_w_paczce(client: AsyncClient) -> None:
    body = {"name": "Most", "slug": "most", "mcp_enabled": True}
    assert (await client.post("/api/connectors", json=body)).status_code == 201
    exported = (await client.get("/api/packages/connectors/most/export")).json()
    await client.delete("/api/connectors/most")
    resp = await client.post("/api/packages/import", json=exported)
    assert resp.status_code == 200, resp.text
    assert (await client.get("/api/connectors/most")).json()["mcp_enabled"] is True
