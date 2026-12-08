"""W6: bindowanie wartości — ścieżka, query, nagłówki i body kształtują odpowiedź (REST i SOAP)
oraz payload eventu publikowanego po endpointzie."""

from httpx import AsyncClient


async def _rest(client: AsyncClient) -> str:
    await client.post("/api/systems", json={"name": "Bank"})
    await client.post("/api/objects", json={"key": "konto", "fields": [{"key": "saldo"}]})
    await client.post("/api/topics", json={"slug": "konta-odczyty", "system": "bank"})
    svc = (await client.post("/api/systems/bank/services", json={"slug": "konta"})).json()
    spec = {
        "behavior": {"kind": "get", "object": "konto", "id": "{{request.path.id}}"},
        "negatives": [
            {
                "when": {"src": "header", "field": "x-kanal", "op": "eq", "value": "zablokowany"},
                "status": 403,
                "code": "konto.kanal",
                "message": "Kanał {{request.header.x-kanal}} zablokowany",
            },
            {
                "when": {
                    "src": "query",
                    "field": "waluta",
                    "op": "not_in",
                    "value": ["PLN", "EUR"],
                },
                "status": 422,
                "body": {"blad": "waluta {{request.query.waluta}} nieobsługiwana"},
            },
        ],
        "success": {
            "status": 200,
            "body": {
                "id": "{{record.id}}",
                "saldo": "{{record.saldo}}",
                "waluta": "{{request.query.waluta}}",
                "tenant": "{{request.header.x-tenant}}",
            },
        },
        "publish": {
            "topic": "konta-odczyty",
            "payload": {"konto": "{{request.path.id}}", "kto": "{{request.header.x-tenant}}"},
        },
    }
    resp = await client.post(
        f"/api/services/{svc['id']}/endpoints",
        json={"method": "GET", "path": "/konta/{id}", "spec": spec},
    )
    assert resp.status_code == 200, resp.text
    rec = (await client.post("/api/objects/konto/records", json={"saldo": "100"})).json()
    return rec["id"]


async def test_rest_sciezka_query_naglowek_ksztaltuja_odpowiedz(client: AsyncClient) -> None:
    rid = await _rest(client)
    resp = await client.get(
        f"/mock/bank/konta/konta/{rid}?waluta=EUR", headers={"x-tenant": "acme"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"id": rid, "saldo": "100", "waluta": "EUR", "tenant": "acme"}
    [event] = (await client.get("/api/topics/konta-odczyty/events")).json()
    assert event["payload"] == {"konto": rid, "kto": "acme"}


async def test_rest_brak_rekordu_404_i_reguly(client: AsyncClient) -> None:
    rid = await _rest(client)
    assert (await client.get("/mock/bank/konta/konta/nie-ma?waluta=PLN")).status_code == 404
    resp = await client.get(f"/mock/bank/konta/konta/{rid}?waluta=USD")
    assert resp.status_code == 422
    assert resp.json() == {"blad": "waluta USD nieobsługiwana"}
    resp = await client.get(
        f"/mock/bank/konta/konta/{rid}?waluta=PLN", headers={"x-kanal": "zablokowany"}
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "Kanał zablokowany zablokowany"


async def test_soap_elementy_koperty_wybieraja_odpowiedz(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "Bank"})
    svc = (
        await client.post("/api/systems/bank/services", json={"slug": "przelewy", "type": "soap"})
    ).json()
    spec = {
        "negatives": [
            {
                "when": {"src": "body", "field": "przelew.kwota", "op": "gt", "value": 1000},
                "status": 500,
                "code": "limit",
                "message": "Limit przekroczony dla {{request.body.przelew.odbiorca}}",
            }
        ],
        "success": {
            "status": 200,
            "body": {"odbiorca": "{{request.body.przelew.odbiorca}}", "ok": True},
        },
    }
    await client.post(
        f"/api/services/{svc['id']}/endpoints",
        json={"method": "POST", "path": "wykonaj", "spec": spec},
    )

    def env(kwota: int) -> str:
        return (
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            f"<soap:Body><wykonaj><przelew><kwota>{kwota}</kwota><odbiorca>Jan</odbiorca>"
            "</przelew></wykonaj></soap:Body></soap:Envelope>"
        )

    resp = await client.post("/soap/bank/przelewy", content=env(10))
    assert resp.status_code == 200
    assert "<ns:odbiorca>Jan</ns:odbiorca>" in resp.text
    resp = await client.post("/soap/bank/przelewy", content=env(5000))
    assert resp.status_code == 500
    assert "Limit przekroczony dla Jan" in resp.text and "soap:Fault" in resp.text
