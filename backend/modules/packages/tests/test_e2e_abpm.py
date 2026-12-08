"""Paczki „Próba E2E” (integracja z ABPM): cztery systemy, każdy w innym protokole, ten sam kształt ładunku
(`zrodlo`, `korelacja`, `dane`), oraz eksport kontraktu (OpenAPI i WSDL) czytany z powrotem importerem freerest."""

import json

import httpx
import pytest
from httpx import AsyncClient

from modules.runtime import webhook
from modules.soap import parse_envelope

E2E = ("e2e-sklep", "e2e-biuro", "e2e-mobile", "e2e-callcenter")
BODY = {"klient": "ACME", "temat": "Reklamacja", "opis": "Karta nie działa"}


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    got: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        got.append(request)
        return httpx.Response(202)

    monkeypatch.setattr(webhook, "transport", httpx.MockTransport(handler))
    return got


async def _install(client: AsyncClient) -> None:
    for slug in E2E:
        resp = await client.post(f"/api/packages/{slug}/install")
        assert resp.status_code == 200, resp.text


def _shape(payload: dict, zrodlo: str) -> None:
    assert payload["zrodlo"] == zrodlo and payload["korelacja"]
    assert payload["dane"] == BODY


async def test_cztery_kanaly_daja_ten_sam_ksztalt(
    client: AsyncClient, sent: list[httpx.Request]
) -> None:
    await _install(client)
    rest = await client.post("/mock/e2e-sklep/zgloszenia/zgloszenia", json=BODY)
    assert rest.status_code == 201
    _shape(json.loads(sent[0].content), "REST")

    fields = "".join(f"<ns:{k}>{v}</ns:{k}>" for k, v in BODY.items())
    envelope = (
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="urn:x">'
        f"<soap:Body><ns:ZarejestrujZgloszenie>{fields}</ns:ZarejestrujZgloszenie></soap:Body>"
        "</soap:Envelope>"
    )
    soap = await client.post("/soap/e2e-biuro/zgloszenia", content=envelope)
    assert soap.status_code == 200, soap.text
    operation, data = parse_envelope(sent[1].content.decode())
    assert operation == "PrzyjmijZgloszenie"
    _shape(data, "SOAP")

    assert (
        await client.post("/mock/e2e-mobile/zgloszenia/zgloszenia", json=BODY)
    ).status_code == 201
    events = (await client.get("/api/topics/e2e-zgloszenia/events")).json()
    items = events["items"] if isinstance(events, dict) else events
    _shape(items[0]["payload"], "Temat")

    cc = await client.post("/mock/e2e-callcenter/zgloszenia/zgloszenia", json=BODY)
    assert cc.status_code == 201
    msgs = (await client.get("/api/queues/e2e-zgloszenia-cc/messages")).json()
    items = msgs["items"] if isinstance(msgs, dict) else msgs
    _shape(items[0]["payload"], "Kolejka")


async def test_potwierdzenie_zmienia_status_i_odrzuca_zly(
    client: AsyncClient, sent: list[httpx.Request]
) -> None:
    await _install(client)
    korelacja = (await client.post("/mock/e2e-sklep/zgloszenia/zgloszenia", json=BODY)).json()[
        "korelacja"
    ]
    base = f"/mock/e2e-sklep/zgloszenia/zgloszenia/{korelacja}"
    bad = await client.post(f"{base}/potwierdzenie", json={"status": "moze"})
    assert bad.status_code == 422
    ok = await client.post(
        f"{base}/potwierdzenie", json={"status": "przyjete", "odpowiedz": "Wymienimy kartę."}
    )
    assert ok.status_code == 200 and ok.json()["status"] == "przyjete"
    got = (await client.get(base)).json()
    assert got["odpowiedz"] == "Wymienimy kartę." and got["kanal"] == "REST"


async def test_kontrakt_openapi_i_wsdl_wraca_przez_importer(client: AsyncClient) -> None:
    await _install(client)
    doc = (await client.get("/api/systems/e2e-sklep/openapi.json")).json()
    assert doc["openapi"].startswith("3.0") and doc["servers"][0]["url"].startswith("http")
    post = doc["paths"]["/mock/e2e-sklep/zgloszenia/zgloszenia"]["post"]
    body = post["requestBody"]["content"]["application/json"]["schema"]
    assert body["required"] == ["klient", "temat"] and "opis" in body["properties"]
    confirm = doc["paths"]["/mock/e2e-sklep/zgloszenia/zgloszenia/{id}/potwierdzenie"]["post"]
    assert confirm["parameters"][0]["name"] == "id" and confirm["summary"].startswith("Potwierdź")
    preview = await client.post(
        "/api/openapi/preview", json={"definition": json.dumps(doc), "system": "kopia"}
    )
    assert preview.status_code == 200, preview.text
    assert len(preview.json()["endpoints"]) == 3

    wsdl = await client.get("/api/systems/e2e-biuro/services/zgloszenia/wsdl")
    assert wsdl.status_code == 200 and wsdl.headers["content-type"].startswith("text/xml")
    assert 'soapAction="ZarejestrujZgloszenie"' in wsdl.text
    preview = await client.post(
        "/api/openapi/preview", json={"definition": wsdl.text, "system": "kopia-soap"}
    )
    assert preview.status_code == 200, preview.text
    assert [e["path"] for e in preview.json()["endpoints"]] == ["ZarejestrujZgloszenie"]
    missing = await client.get("/api/systems/e2e-sklep/services/zgloszenia/wsdl")
    assert missing.status_code == 404
