"""Przykładowa paczka `sklep-zaplecze`: złożony mapping JSON → REST i XSLT → SOAP, oba przez prawdziwe mocki."""

import pytest
from httpx import AsyncClient

from app.core import outbound
from modules.packages import read_seed

pytestmark = pytest.mark.acceptance


async def test_przyklad_sklep(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outbound, "transport", client._transport)
    resp = await client.post("/api/packages/sklep-zaplecze/install")
    assert resp.status_code == 200 and resp.json()["warnings"] == [], resp.text
    conn = (await client.get("/api/connectors/sklep")).json()
    assert conn["warnings"] == []
    ops = read_seed("sklep-zaplecze")["connectors"][0]["exposed"]["services"][0]["operations"]
    order, invoice = (o["request"] for o in ops)

    resp = await client.post("/connect/sklep/api/orders", json=order)
    assert resp.status_code == 201, resp.text
    assert resp.json() == {
        "orderId": "ERP-A-1001",
        "status": "accepted",
        "message": "Zamówienie przyjęte dla JAN KOWALSKI.",
    }
    [run] = (await client.get("/api/connectors/sklep/runs?operation=shop-order")).json()
    sent = next(s for s in run["steps"] if s["step"] == "target")["request"]["body"]
    assert sent["orderDate"] == "07.12.2026" and sent["buyer"]["priority"] == 1
    assert sent["shipTo"] == {
        "line": "Długa 5, 80-001 Gdańsk",
        "postalCode": "80001",
        "carrier": "PACZKOMAT",
    }
    assert sent["lines"][1] == {
        "position": 1,
        "code": "MS-07",
        "description": "Mysz",
        "quantity": 1,
        "unitPrice": 79.5,
        "labels": ["biuro"],
    }

    resp = await client.post("/connect/sklep/api/invoices", json=invoice)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"invoiceNumber": "FV/A-1001", "issued": True, "gross": 410.75}
