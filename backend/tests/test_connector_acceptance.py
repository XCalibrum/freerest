"""Akceptacja Łącznika (integrator, D30–D37): A woła B (`/connect/**`), B mapuje i woła C (mock `klienty`).

C to ta sama aplikacja freerest: wywołania wychodzące idą przez transport ASGI klienta testów.
Uruchomienie: `cd backend && .venv/Scripts/python -m pytest -m acceptance`.
"""

import json

import pytest
from httpx import AsyncClient

from app.core import outbound

pytestmark = pytest.mark.acceptance

KEY = {"x-crm-key": "sf-demo-123"}
SALESFORCE = {"FirstName": " Jan ", "LastName": "Kowalski", "Pesel__c": "90010112345"}


@pytest.fixture
async def crm(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> AsyncClient:
    monkeypatch.setattr(outbound, "transport", client._transport)
    assert (await client.post("/api/packages/klienty/install")).status_code == 200
    cred = await client.post(
        "/api/credentials",
        json={"name": "Bank API (demo)", "kind": "bearer", "secret": {"token": "demo-bearer-42"}},
    )
    assert cred.status_code == 201
    resp = await client.post("/api/packages/integrator-demo/install")
    assert resp.status_code == 200 and resp.json()["warnings"] == []
    return client


async def _bank_service(client: AsyncClient) -> str:
    return (await client.get("/api/systems/klienty/services")).json()[0]["id"]


async def test_connector_acceptance(crm: AsyncClient) -> None:
    # sukces z mappingiem w obie strony
    resp = await crm.post("/connect/crm/klient/customers", json=SALESFORCE, headers=KEY)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["Status"] == "ACTIVE" and created["Id"]
    got = await crm.get(f"/connect/crm/klient/customers/{created['Id']}", headers=KEY)
    assert got.status_code == 200, got.text
    assert got.json() == {"FirstName": "Jan", "LastName": "Kowalski", "Status": "AKTYWNY"}
    runs = (await crm.get("/api/connectors/crm/runs?operation=crm-create")).json()
    target = next(s for s in runs[0]["steps"] if s["step"] == "target")
    assert target["request"]["body"]["firstName"] == "Jan"  # trim z mappingu
    assert target["request"]["body"]["pesel"] == "*******2345"  # PESEL maskowany w krokach
    assert target["request"]["headers"]["Authorization"] == "***"
    assert "demo-bearer-42" not in json.dumps(runs)
    assert "90010112345" not in json.dumps(runs[0]["steps"][0])

    # 404 zmapowany na customer.not_found z kodem banku
    missing = await crm.get("/connect/crm/klient/customers/nie-ma", headers=KEY)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "customer.not_found"
    assert missing.json()["error"]["message"] == "Nie ma klienta nie-ma."
    assert missing.json()["error"]["bankCode"]

    # duplikat w banku: 409 zmapowany
    dup = await crm.post("/connect/crm/klient/customers", json=SALESFORCE, headers=KEY)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "customer.duplicate"


async def test_connector_acceptance_awarie_c(crm: AsyncClient) -> None:
    service_id = await _bank_service(crm)
    # awaria C (503): dwa ponowienia, potem zmapowany 502
    assert (
        await crm.put(f"/api/services/{service_id}/fault", json={"fault_mode": "unavailable"})
    ).status_code == 200
    resp = await crm.post(
        "/connect/crm/klient/customers", json={**SALESFORCE, "Pesel__c": "80010112345"}, headers=KEY
    )
    assert resp.status_code == 502 and resp.json()["error"]["code"] == "crm.bank_unavailable"
    runs = (await crm.get("/api/connectors/crm/runs?only_errors=true")).json()
    assert [s["attempt"] for s in runs[0]["steps"] if s["step"] == "target"] == [1, 2, 3]
    # timeout C (stan „timeout” mocka): 504 connector.timeout po limicie łącznika
    await crm.patch("/api/connectors/crm", json={"timeout_ms": 300})
    await crm.put(
        f"/api/services/{service_id}/fault", json={"fault_mode": "timeout", "fault_delay": "5s"}
    )
    resp = await crm.post(
        "/connect/crm/klient/customers", json={**SALESFORCE, "Pesel__c": "70010112345"}, headers=KEY
    )
    assert resp.status_code == 504 and resp.json()["error"]["code"] == "connector.timeout"


ENVELOPE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:c="urn:crm">'
    "<soapenv:Body><c:CreateCustomer><c:FirstName>Anna</c:FirstName><c:LastName>Nowak</c:LastName>"
    "<c:Pesel__c>85050512345</c:Pesel__c></c:CreateCustomer></soapenv:Body></soapenv:Envelope>"
)


async def test_connector_acceptance_soap_i_kolejka(crm: AsyncClient) -> None:
    conn = (await crm.get("/api/connectors/crm")).json()
    create = conn["routes"][0]
    template = conn["exposed"]["services"][0]["operations"][0]
    soap_op = {**template, "id": "soap-create", "operation": "CreateCustomer"}
    queue_op = {**template, "id": "queue-create", "queue": "crm-in", "reply_queue": "crm-out"}
    for slug in ("crm-in", "crm-out"):
        assert (
            await crm.post("/api/queues", json={"slug": slug, "system": "crm"})
        ).status_code == 200
    conn["exposed"]["services"] += [
        {"slug": "ws", "kind": "soap", "operations": [soap_op]},
        {"slug": "kolejka", "kind": "rabbit", "operations": [queue_op]},
    ]
    conn["routes"] += [
        {**create, "exposed_op": "soap-create"},
        {**create, "exposed_op": "queue-create"},
    ]
    resp = await crm.patch(
        "/api/connectors/crm", json={"exposed": conn["exposed"], "routes": conn["routes"]}
    )
    assert resp.status_code == 200, resp.text
    resp = await crm.post(
        "/connect-soap/crm/ws", content=ENVELOPE, headers={"content-type": "text/xml"}
    )
    assert resp.status_code == 200, resp.text
    assert "<ns:Status>ACTIVE</ns:Status>" in resp.text

    message = {"FirstName": "Ewa", "LastName": "Lis", "Pesel__c": "75050512345"}
    resp = await crm.post(
        "/api/queues/crm-in/messages",
        json={"payload": message, "properties": {"correlation_id": "sf-777"}},
    )
    assert resp.status_code == 200, resp.text
    [reply] = (await crm.get("/api/queues/crm-out/messages")).json()
    assert reply["payload"]["Status"] == "ACTIVE"
    assert reply["properties"]["correlation_id"] == "sf-777"
