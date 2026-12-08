"""W5: stany awarii usługi i endpointu z domyślnymi statusami i powrotem do działania."""

import time

import pytest
from httpx import AsyncClient

SOAP_CREATE = (
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body><create_towar><n>A</n></create_towar></soap:Body></soap:Envelope>"
)


async def _sklep(client: AsyncClient) -> dict:
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post(
        "/api/objects", json={"key": "towar", "systems": ["sklep"], "fields": [{"key": "n"}]}
    )
    return (await client.get("/api/objects/towar/exposure?system=sklep")).json()


async def test_niedostepna_domyslnie_503_i_powrot(client: AsyncClient) -> None:
    exp = await _sklep(client)
    sid = exp["rest"]["service_id"]
    resp = await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "unavailable"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["fault_status"] == 503
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "service.unavailable"
    await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "ok"})
    assert (await client.get("/mock/sklep/towar-rest/towar")).status_code == 200


async def test_kazdy_tryb_ma_wlasne_wartosci(client: AsyncClient) -> None:
    exp = await _sklep(client)
    sid = exp["rest"]["service_id"]
    await client.put(
        f"/api/services/{sid}/fault",
        json={
            "fault_mode": "error",
            "fault_status": 502,
            "fault_code": "upstream.bad",
            "fault_message": "Zły dostawca",
        },
    )
    resp = await client.post("/mock/sklep/towar-rest/towar", json={"n": "A"})
    assert resp.status_code == 502
    assert resp.json()["error"] == {"code": "upstream.bad", "message": "Zły dostawca"}
    # przełączenie na „niedostępna" daje wartości tego trybu, nie wspólnych pól
    svc = (
        await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "unavailable"})
    ).json()
    assert (svc["fault_status"], svc["fault_code"]) == (503, "service.unavailable")
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "service.unavailable"
    # powrót do „błąd" odtwarza zapisane dla niego wartości
    svc = (await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "error"})).json()
    assert (svc["fault_status"], svc["fault_code"]) == (502, "upstream.bad")
    assert svc["fault_presets"]["error"] == {
        "status": 502,
        "code": "upstream.bad",
        "message": "Zły dostawca",
    }
    await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "ok"})
    assert (await client.get("/mock/sklep/towar-rest/towar")).status_code == 200


async def test_soap_fault_server_dla_5xx(client: AsyncClient) -> None:
    exp = await _sklep(client)
    await client.put(
        f"/api/services/{exp['soap']['service_id']}/fault", json={"fault_mode": "unavailable"}
    )
    resp = await client.post("/soap/sklep/towar-soap", content=SOAP_CREATE)
    assert resp.status_code == 503
    assert "<faultcode>soap:Server</faultcode>" in resp.text


async def test_timeout_i_opoznienie(client: AsyncClient) -> None:
    exp = await _sklep(client)
    sid = exp["rest"]["service_id"]
    await client.put(
        f"/api/services/{sid}/fault", json={"fault_mode": "timeout", "fault_delay": "120"}
    )
    started = time.perf_counter()
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 504
    assert time.perf_counter() - started >= 0.1
    await client.put(
        f"/api/services/{sid}/fault", json={"fault_mode": "slow", "fault_delay": "120"}
    )
    started = time.perf_counter()
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 200
    assert time.perf_counter() - started >= 0.1


async def test_zerwane_polaczenie(client: AsyncClient) -> None:
    exp = await _sklep(client)
    await client.put(
        f"/api/services/{exp['rest']['service_id']}/fault", json={"fault_mode": "reset"}
    )
    with pytest.raises(ConnectionResetError):
        await client.get("/mock/sklep/towar-rest/towar")


async def test_awaria_pojedynczego_endpointu(client: AsyncClient) -> None:
    exp = await _sklep(client)
    get_list = next(
        e for e in exp["rest"]["endpoints"] if e["method"] == "GET" and "{" not in e["path"]
    )
    resp = await client.put(f"/api/endpoints/{get_list['id']}/fault", json={"mode": "error"})
    assert resp.status_code == 200, resp.text
    assert (await client.get("/mock/sklep/towar-rest/towar")).status_code == 500
    # pozostałe endpointy działają
    assert (await client.post("/mock/sklep/towar-rest/towar", json={"n": "A"})).status_code == 201
    await client.put(f"/api/endpoints/{get_list['id']}/fault", json={"mode": "ok"})
    assert (await client.get("/mock/sklep/towar-rest/towar")).status_code == 200
    resp = await client.put(f"/api/endpoints/{get_list['id']}/fault", json={"mode": "zle"})
    assert resp.status_code == 400


async def test_awaria_endpointu_ma_wlasne_wartosci_trybów(client: AsyncClient) -> None:
    exp = await _sklep(client)
    get_list = next(
        e for e in exp["rest"]["endpoints"] if e["method"] == "GET" and "{" not in e["path"]
    )
    await client.put(
        f"/api/endpoints/{get_list['id']}/fault",
        json={"mode": "error", "status": 502, "code": "upstream.bad"},
    )
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "upstream.bad"
    # przełączenie trybu nie dziedziczy wartości po „błądzie”
    svc = (
        await client.put(f"/api/endpoints/{get_list['id']}/fault", json={"mode": "unavailable"})
    ).json()
    assert (svc["spec"]["fault"]["status"], svc["spec"]["fault"]["code"]) == (
        503,
        "service.unavailable",
    )
    assert (await client.get("/mock/sklep/towar-rest/towar")).status_code == 503
    # powrót do „błąd" odtwarza jego status
    svc = (
        await client.put(f"/api/endpoints/{get_list['id']}/fault", json={"mode": "error"})
    ).json()
    assert (svc["spec"]["fault"]["status"], svc["spec"]["fault"]["code"]) == (502, "upstream.bad")
    await client.put(f"/api/endpoints/{get_list['id']}/fault", json={"mode": "ok"})
    assert (await client.get("/mock/sklep/towar-rest/towar")).status_code == 200


async def test_status_numeryczny_obie_strony(client: AsyncClient) -> None:
    exp = await _sklep(client)
    sid = exp["rest"]["service_id"]
    # usługa: zły status wraca z 400 (kod i lista błędów), nie crashuje serwera
    resp = await client.put(
        f"/api/services/{sid}/fault", json={"fault_mode": "error", "fault_status": "abc"}
    )
    assert resp.status_code == 400
    assert any("status HTTP" in i for i in resp.json()["error"]["issues"])
    resp = await client.put(
        f"/api/services/{sid}/fault", json={"fault_mode": "error", "fault_status": 999}
    )
    assert resp.status_code == 400
    # poprawny status przechodzi i wchodzi w odpowiedź awarii
    resp = await client.put(
        f"/api/services/{sid}/fault", json={"fault_mode": "error", "fault_status": 502}
    )
    assert resp.status_code == 200
    assert resp.json()["fault_status"] == 502
    await client.put(f"/api/services/{sid}/fault", json={"fault_mode": "ok"})
    # endpoint: to samo
    ep = next(e for e in exp["rest"]["endpoints"] if e["method"] == "GET" and "{" not in e["path"])
    resp = await client.put(
        f"/api/endpoints/{ep['id']}/fault", json={"mode": "error", "status": "abc"}
    )
    assert resp.status_code == 400
    resp = await client.put(
        f"/api/endpoints/{ep['id']}/fault", json={"mode": "error", "status": 502}
    )
    assert resp.status_code == 200
    assert resp.json()["spec"]["fault"]["status"] == 502
    await client.put(f"/api/endpoints/{ep['id']}/fault", json={"mode": "ok"})
