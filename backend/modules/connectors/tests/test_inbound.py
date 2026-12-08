"""Wystawienie łącznika REST i SOAP end-to-end. C = mock `klienty` freerest (przez ASGI)."""

import pytest
from httpx import AsyncClient

from app.core import outbound

ERRORS_B = [
    {
        "id": "dup",
        "name": "Duplikat",
        "status": 409,
        "body": {"error": {"code": "customer.duplicate", "message": "Klient już istnieje."}},
    },
    {
        "id": "down",
        "name": "Bank niedostępny",
        "status": 502,
        "body": {"error": {"code": "crm.bank_down", "message": "Bank chwilowo niedostępny."}},
    },
]
REQUEST_MAPPING = [
    {"target": "body.firstName", "source": "request.body.FirstName"},
    {"target": "body.lastName", "source": "request.body.LastName"},
    {"target": "body.pesel", "source": "request.body.Pesel__c"},
]
RESPONSE_MAPPING = [
    {"target": "Id", "source": "response.body.id"},
    {
        "target": "Status",
        "source": "response.body.status",
        "transform": [
            {"name": "lookup", "args": {"table": {"aktywny": "ACTIVE", "zablokowany": "BLOCKED"}}}
        ],
    },
]
ROUTE = {
    "request_mapping": REQUEST_MAPPING,
    "response_mapping": RESPONSE_MAPPING,
    "errors": [{"source": "c409", "target": "dup"}, {"source": "c503", "target": "down"}],
}
CRM = {
    "name": "CRM",
    "slug": "crm",
    "exposed": {
        "services": [
            {
                "slug": "klient",
                "kind": "rest",
                "auth": {"header": "x-crm-key", "expected": "sf-123"},
                "operations": [
                    {"id": "create", "method": "POST", "path": "/customers", "errors": ERRORS_B}
                ],
            },
            {
                "slug": "ws",
                "kind": "soap",
                "operations": [
                    {"id": "soap-create", "operation": "CreateCustomer", "errors": ERRORS_B}
                ],
            },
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
                        "errors": [
                            {"id": "c409", "status": "409"},
                            {"id": "c503", "status": "503"},
                        ],
                    }
                ],
            }
        ]
    },
    "routes": [
        {"exposed_op": "create", "target_op": "bank-create", **ROUTE},
        {"exposed_op": "soap-create", "target_op": "bank-create", **ROUTE},
    ],
}
SALESFORCE = {"FirstName": "Jan", "LastName": "Kowalski", "Pesel__c": "90010112345"}
KEY = {"x-crm-key": "sf-123"}


@pytest.fixture
async def bank(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> AsyncClient:
    """System C to ta sama aplikacja freerest z paczką `klienty`: wywołania wychodzące idą przez ASGI."""
    assert (await client.post("/api/packages/klienty/install")).status_code == 200
    monkeypatch.setattr(outbound, "transport", client._transport)
    resp = await client.post("/api/connectors", json=CRM)
    assert resp.status_code == 201, resp.text
    return client


async def test_salesforce_do_banku_i_z_powrotem(bank: AsyncClient) -> None:
    resp = await bank.post("/connect/crm/klient/customers", json=SALESFORCE, headers=KEY)
    assert resp.status_code == 201, resp.text
    assert resp.json()["Status"] == "ACTIVE" and resp.json()["Id"]
    assert resp.headers["x-correlation-id"]
    runs = (await bank.get("/api/connectors/crm/runs?operation=create")).json()
    target = next(s for s in runs[0]["steps"] if s["step"] == "target")
    assert target["request"]["body"]["firstName"] == "Jan"
    assert target["request"]["headers"]["x-api-key"] == "***"
    again = await bank.post("/connect/crm/klient/customers", json=SALESFORCE, headers=KEY)
    assert again.status_code == 409 and again.json()["error"]["code"] == "customer.duplicate"


async def test_zly_naglowek_auth_401_i_brak_trasy(bank: AsyncClient) -> None:
    resp = await bank.post(
        "/connect/crm/klient/customers", json=SALESFORCE, headers={"x-crm-key": "zly"}
    )
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "connector.unauthorized"
    assert (await bank.post("/connect/nie-ma/klient/customers", json={})).status_code == 404
    assert (await bank.post("/connect/crm/inna/customers", json={})).status_code == 404
    assert (await bank.get("/connect/crm/klient/customers", headers=KEY)).status_code == 405
    assert (await bank.post("/connect/crm/klient/inne", json={})).status_code == 404
    activity = (await bank.get("/api/systems/crm/activity")).json()
    assert any(a.get("kind") == "connector" and a.get("status") == 401 for a in activity)


async def test_awaria_c_daje_zmapowany_blad(bank: AsyncClient) -> None:
    service_id = (await bank.get("/api/systems/klienty/services")).json()[0]["id"]
    resp = await bank.put(f"/api/services/{service_id}/fault", json={"fault_mode": "unavailable"})
    assert resp.status_code == 200, resp.text
    resp = await bank.post("/connect/crm/klient/customers", json=SALESFORCE, headers=KEY)
    assert resp.status_code == 502
    assert resp.json() == {
        "error": {"code": "crm.bank_down", "message": "Bank chwilowo niedostępny."}
    }


ENVELOPE = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:c="urn:crm">'
    "<soapenv:Body><c:{op}><c:FirstName>Anna</c:FirstName><c:LastName>Nowak</c:LastName>"
    "<c:Pesel__c>85050512345</c:Pesel__c></c:{op}></soapenv:Body></soapenv:Envelope>"
)


async def test_wejscie_soap_koperta_i_fault(bank: AsyncClient) -> None:
    xml = {"content-type": "text/xml"}
    resp = await bank.post(
        "/connect-soap/crm/ws", content=ENVELOPE.format(op="CreateCustomer"), headers=xml
    )
    assert resp.status_code == 200, resp.text
    assert "CreateCustomerResponse" in resp.text and "<ns:Status>ACTIVE</ns:Status>" in resp.text
    resp = await bank.post(
        "/connect-soap/crm/ws", content=ENVELOPE.format(op="CreateCustomer"), headers=xml
    )
    assert resp.status_code == 409
    assert "soap:Fault" in resp.text and "customer.duplicate" in resp.text
    resp = await bank.post("/connect-soap/crm/ws", content=ENVELOPE.format(op="Inna"), headers=xml)
    assert resp.status_code == 400 and "CreateCustomer" in resp.text
    resp = await bank.post("/connect-soap/crm/ws", content="<zle", headers=xml)
    assert resp.status_code == 400 and "soap:Fault" in resp.text
    assert (
        await bank.post("/connect-soap/crm/klient", content="<x/>", headers=xml)
    ).status_code == 404


async def test_tester_operacji_zwraca_kroki(bank: AsyncClient) -> None:
    resp = await bank.post(
        "/api/connectors/crm/test/create", json={"body": {**SALESFORCE, "Pesel__c": "70070712345"}}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == 201 and body["body"]["Status"] == "ACTIVE"
    assert [s["step"] for s in body["steps"]] == ["input", "request_mapping", "target", "output"]
