"""Wysyłka zwrotna `publish.webhook`: JSON i koperta SOAP do zewnętrznego systemu, wynik w logu systemu."""

import json

import httpx
import pytest
from httpx import AsyncClient

from modules.runtime import webhook
from modules.soap import parse_envelope

SPEC = {
    "success": {"status": 201, "body": {"ok": True}},
    "publish": {
        "payload": {
            "zrodlo": "REST",
            "korelacja": "{{request.body.nr}}",
            "dane": {"klient": "{{request.body.klient}}", "pilne": True, "uwagi": None},
        },
    },
}


@pytest.fixture
def received(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    got: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        got.append(request)
        if request.url.host == "padniety":
            raise httpx.ConnectError("brak połączenia")
        return httpx.Response(202, json={"ok": True})

    monkeypatch.setattr(webhook, "transport", httpx.MockTransport(handler))
    return got


async def _mock(client: AsyncClient, hook: dict) -> None:
    await client.post("/api/systems", json={"name": "Sklep"})
    svc = await client.post("/api/systems/sklep/services", json={"slug": "zgl", "type": "rest"})
    spec = {**SPEC, "publish": {**SPEC["publish"], "webhook": hook}}
    ep = await client.post(
        f"/api/services/{svc.json()['id']}/endpoints",
        json={"method": "POST", "path": "/zgloszenia", "spec": spec},
    )
    assert ep.status_code == 200, ep.text


async def test_json_webhook_sends_payload_and_logs_it(
    client: AsyncClient, received: list[httpx.Request]
) -> None:
    await _mock(client, {"url": "http://abpm:8100/api/hooks/TOKEN-DLUGI-0123456789"})
    resp = await client.post("/mock/sklep/zgl/zgloszenia", json={"nr": "Z-1", "klient": "ACME"})
    assert resp.status_code == 201
    assert len(received) == 1 and received[0].headers["content-type"] == "application/json"
    assert json.loads(received[0].content) == {
        "zrodlo": "REST",
        "korelacja": "Z-1",
        "dane": {"klient": "ACME", "pilne": True, "uwagi": None},
    }
    activity = (await client.get("/api/systems/sklep/activity")).json()
    items = activity["items"] if isinstance(activity, dict) else activity
    hook = next(i for i in items if i["kind"] == "webhook")
    assert hook["status"] == 202 and hook["target"] == "POST http://abpm:8100/api/hooks/***"


async def test_soap_webhook_sends_envelope(
    client: AsyncClient, received: list[httpx.Request]
) -> None:
    await _mock(
        client,
        {
            "url": "http://abpm/api/soap/T",
            "format": "soap",
            "operation": "PrzyjmijZgloszenie",
            "namespace": "urn:proba",
        },
    )
    await client.post("/mock/sklep/zgl/zgloszenia", json={"nr": "Z-2", "klient": "ACME"})
    req = received[0]
    assert req.headers["content-type"].startswith("text/xml")
    assert req.headers["soapaction"] == '"PrzyjmijZgloszenie"'
    operation, data = parse_envelope(req.content.decode())
    assert operation == "PrzyjmijZgloszenie"
    assert data["korelacja"] == "Z-2" and data["dane"]["pilne"] == "true"


async def test_unreachable_receiver_does_not_break_mock(
    client: AsyncClient, received: list[httpx.Request]
) -> None:
    await _mock(client, {"url": "http://padniety/hook"})
    resp = await client.post("/mock/sklep/zgl/zgloszenia", json={"nr": "Z-3", "klient": "A"})
    assert resp.status_code == 201
    activity = (await client.get("/api/systems/sklep/activity")).json()
    items = activity["items"] if isinstance(activity, dict) else activity
    assert next(i for i in items if i["kind"] == "webhook")["status"] == 0


def test_bad_url_and_format_are_rejected() -> None:
    with pytest.raises(ValueError):
        webhook.build_request({"url": "ftp://x"}, {})
    with pytest.raises(ValueError):
        webhook.build_request({"url": "http://x", "format": "xml"}, {})
