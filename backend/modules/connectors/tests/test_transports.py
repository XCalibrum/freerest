"""R20b: transporty REST i SOAP do C (MockTransport): klasyfikacja wyniku, poświadczenia, SOAP Fault."""

import base64
import json

import httpx
import pytest
from httpx import AsyncClient

from app.core import outbound
from modules.connectors.tests.helpers import TG_OP, connector
from modules.connectors.transports.registry import TRANSPORTS
from modules.credentials import ResolvedCredential

REST = {
    "kind": "rest",
    "base_url": "http://bank.local/api",
    "method": "POST",
    "path": "/customers/{{request.path.id}}",
}
SOAP = {
    "kind": "soap",
    "url": "http://bank.local/ws",
    "operation": "OpenAccount",
    "action": "urn:open",
    "namespace": "urn:bank",
}


def use(monkeypatch: pytest.MonkeyPatch, handler) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(outbound, "transport", httpx.MockTransport(wrapped))
    return seen


async def call(target, payload=None, cred=None, ctx=None):
    return await TRANSPORTS[target["kind"]].call(target, payload, cred, 1.0, ctx or {})


async def test_rest_ok_adres_z_szablonu_i_bearer(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = use(monkeypatch, lambda r: httpx.Response(201, json={"id": "7"}))
    cred = ResolvedCredential(id="c", name="b", kind="bearer", secret={"token": "TAJNY"})
    target = {**REST, "headers": {"X-Trace": "{{request.header.trace}}"}, "query": {"src": "crm"}}
    ctx = {"request": {"path": {"id": "a b/1"}, "header": {"trace": "t-1"}}}
    res = await call(target, {"first_name": "Jan"}, cred, ctx)
    assert res.outcome == "ok" and res.status == 201 and res.body == {"id": "7"}
    req = seen[0]
    assert str(req.url) == "http://bank.local/api/customers/a%20b%2F1?src=crm"
    assert req.headers["Authorization"] == "Bearer TAJNY"
    assert req.headers["X-Trace"] == "t-1"
    assert json.loads(req.content) == {"first_name": "Jan"}
    assert res.request["headers"]["Authorization"] == "***"
    assert "TAJNY" not in json.dumps(res.to_dict())


async def test_rest_basic_w_naglowku(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = use(monkeypatch, lambda r: httpx.Response(200, json={}))
    cred = ResolvedCredential(
        id="c", name="b", kind="basic", secret={"username": "u", "password": "p"}
    )
    await call({**REST, "method": "GET"}, None, cred)
    assert seen[0].headers["Authorization"] == "Basic " + base64.b64encode(b"u:p").decode()
    assert seen[0].content == b""


@pytest.mark.parametrize(
    ("handler", "outcome", "status"),
    [
        (lambda r: httpx.Response(404, json={"error": {"code": "nf"}}), "http_error", 404),
        (lambda r: httpx.Response(503, text="down"), "http_error", 503),
        (
            lambda r: httpx.Response(
                200, text="{zły", headers={"content-type": "application/json"}
            ),
            "invalid_response",
            200,
        ),
    ],
)
async def test_rest_klasyfikacja_odpowiedzi(monkeypatch, handler, outcome, status) -> None:
    use(monkeypatch, handler)
    res = await call(REST, {})
    assert (res.outcome, res.status) == (outcome, status)


async def test_rest_timeout_i_brak_polaczenia(monkeypatch: pytest.MonkeyPatch) -> None:
    def timeout(r):
        raise httpx.ReadTimeout("t", request=r)

    def refused(r):
        raise httpx.ConnectError("refused", request=r)

    use(monkeypatch, timeout)
    assert (await call(REST, {})).outcome == "timeout"
    use(monkeypatch, refused)
    res = await call(REST, {})
    assert res.outcome == "connection" and res.status == 0


async def test_rest_odrzucony_oauth_to_blad_http(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, lambda r: httpx.Response(401))
    cred = ResolvedCredential(
        id="c",
        name="o",
        kind="oauth2_client_credentials",
        secret={"client_id": "a", "client_secret": "b"},
        meta={"token_url": "http://idp/token"},
    )
    res = await call(REST, {}, cred)
    assert res.outcome == "http_error" and res.status == 401


async def test_soap_11_sukces_i_naglowek_akcji(monkeypatch: pytest.MonkeyPatch) -> None:
    ok = (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
        '<b:OpenAccountResponse xmlns:b="urn:bank"><b:Number>PL01</b:Number></b:OpenAccountResponse>'
        "</s:Body></s:Envelope>"
    )
    seen = use(
        monkeypatch, lambda r: httpx.Response(200, text=ok, headers={"content-type": "text/xml"})
    )
    res = await call(SOAP, {"Name": "Jan"})
    assert res.outcome == "ok" and res.body == {"Number": "PL01"}
    assert seen[0].headers["SOAPAction"] == '"urn:open"'
    assert b"<ns:OpenAccount><ns:Name>Jan</ns:Name></ns:OpenAccount>" in seen[0].content


async def test_soap_fault_11_i_12(monkeypatch: pytest.MonkeyPatch) -> None:
    fault11 = (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault>'
        "<faultcode>s:Client</faultcode><faultstring>Zły PESEL</faultstring>"
        "<detail><code>PESEL_INVALID</code></detail></s:Fault></s:Body></s:Envelope>"
    )
    use(monkeypatch, lambda r: httpx.Response(500, text=fault11))
    res = await call(SOAP, {})
    assert res.outcome == "soap_fault"
    assert res.fault == {
        "code": "Client",
        "string": "Zły PESEL",
        "detail": {"code": "PESEL_INVALID"},
    }
    fault12 = (
        '<env:Envelope xmlns:env="http://www.w3.org/2003/05/soap-envelope"><env:Body><env:Fault>'
        "<env:Code><env:Value>env:Receiver</env:Value></env:Code>"
        '<env:Reason><env:Text xml:lang="pl">Awaria</env:Text></env:Reason></env:Fault></env:Body></env:Envelope>'
    )
    seen = use(monkeypatch, lambda r: httpx.Response(500, text=fault12))
    res = await call({**SOAP, "soap_version": "1.2"}, {})
    assert (
        res.outcome == "soap_fault"
        and res.fault["code"] == "Receiver"
        and res.fault["string"] == "Awaria"
    )
    assert 'action="urn:open"' in seen[0].headers["Content-Type"]
    assert b"http://www.w3.org/2003/05/soap-envelope" in seen[0].content


async def test_test_target_z_api(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = use(monkeypatch, lambda r: httpx.Response(200, json={"pong": True}))
    cred = (
        await client.post(
            "/api/credentials", json={"name": "Bank", "kind": "bearer", "secret": {"token": "S3"}}
        )
    ).json()
    body = connector(
        name="Ping", slug="ping", target_op={"path": "/ping"}, credential_id=cred["id"]
    )
    assert (await client.post("/api/connectors", json=body)).status_code == 201
    resp = await client.post(
        f"/api/connectors/ping/test-target/{TG_OP}", json={"payload": {"a": 1}}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["outcome"] == "ok" and resp.json()["body"] == {"pong": True}
    assert seen[0].headers["Authorization"] == "Bearer S3"
    assert "S3" not in resp.text
