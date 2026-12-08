"""Testy dyspozytora mocków przez pełne API."""

from httpx import AsyncClient

CUSTOMER = {
    "key": "klient",
    "name": "Klient",
    "fields": [
        {"key": "pesel", "label": "PESEL", "required": True, "unique": True, "masked": True},
        {
            "key": "status",
            "label": "Status",
            "type": "choice",
            "options": ["aktywny", "zablokowany"],
        },
    ],
}


async def setup_customer_mock(client: AsyncClient, auth: bool = True) -> str:
    await client.post("/api/objects", json=CUSTOMER)
    await client.post("/api/systems", json={"name": "CRM"})
    svc = await client.post("/api/systems/crm/services", json={"slug": "klienci", "type": "rest"})
    service_id = svc.json()["id"]
    spec = {
        "auth": {"header": "x-token", "expected": "Tajny", "fail_code": "klienci.denied"},
        "params": [{"name": "pesel", "in": "body", "required": True}],
        "behavior": {
            "kind": "create",
            "object": "klient",
            "map": {"pesel": "{{request.body.pesel}}", "status": "aktywny"},
            "conflict_status": 409,
            "conflict_code": "klienci.duplicate",
        },
        "success": {"status": 201, "body": {"id": "{{record.id}}", "status": "{{record.status}}"}},
        "publish": {
            "topic": "klient-eventy",
            "payload": {"typ": "utworzono", "id": "{{record.id}}"},
        },
    }
    ep = await client.post(
        f"/api/services/{service_id}/endpoints",
        json={"method": "POST", "path": "/customers", "spec": spec},
    )
    assert ep.status_code == 200
    await client.post("/api/topics", json={"slug": "klient-eventy"})
    return service_id


async def test_create_przechodzi_auth_i_binding(client: AsyncClient) -> None:
    await setup_customer_mock(client)
    resp = await client.post("/mock/crm/klienci/customers", json={"pesel": "12345678901"})
    assert resp.status_code == 401  # brak nagłówka
    assert resp.json()["error"]["code"] == "klienci.denied"

    resp = await client.post(
        "/mock/crm/klienci/customers", json={"pesel": "12345678901"}, headers={"x-token": "Tajny"}
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["status"] == "aktywny"

    resp = await client.get("/api/topics/klient-eventy/events")
    events = resp.json()
    assert events[0]["payload"]["typ"] == "utworzono"
    assert events[0]["payload"]["id"] == created["id"]

    resp = await client.post(
        "/mock/crm/klienci/customers", json={"pesel": "12345678901"}, headers={"x-token": "Tajny"}
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "klienci.duplicate"


async def test_log_wywolan_maskuje_wrazliwe(client: AsyncClient) -> None:
    await setup_customer_mock(client)
    services = (await client.get("/api/systems/crm/services")).json()
    service_id = services[0]["id"]
    await client.post(
        "/mock/crm/klienci/customers", json={"pesel": "44455566677"}, headers={"x-token": "Tajny"}
    )
    resp = await client.get(f"/api/services/{service_id}/calls")
    calls = resp.json()
    assert calls[0]["status"] == 201
    assert str(calls[0]["response"]).find("44455566677") == -1  # PESEL zamaskowany w logu


async def test_switch_awarii_i_auth_awarii(client: AsyncClient) -> None:
    service_id = await setup_customer_mock(client)
    await client.put(f"/api/services/{service_id}", json={"fault_enabled": True})
    resp = await client.post(
        "/mock/crm/klienci/customers", json={"pesel": "777"}, headers={"x-token": "Tajny"}
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "service.unavailable"
    await client.put(
        f"/api/services/{service_id}", json={"fault_enabled": False, "auth_fault_enabled": True}
    )
    resp = await client.post(
        "/mock/crm/klienci/customers", json={"pesel": "777"}, headers={"x-token": "Tajny"}
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.unavailable"


async def test_co_piaty_request_429(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "AML"})
    svc = await client.post("/api/systems/aml/services", json={"slug": "check"})
    service_id = svc.json()["id"]
    spec = {
        "every_nth": {"n": 5, "status": 429, "code": "aml.rate"},
        "success": {"status": 200, "body": {"decision": "accept"}},
    }
    await client.post(
        f"/api/services/{service_id}/endpoints",
        json={"method": "POST", "path": "/checks", "spec": spec},
    )
    for i in range(1, 5):
        resp = await client.post("/mock/aml/check/checks", json={})
        assert resp.status_code == 200, i
    resp = await client.post("/mock/aml/check/checks", json={})
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "aml.rate"


async def test_soap_envelope(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "SAP"})
    svc = await client.post("/api/systems/sap/services", json={"slug": "faktury", "type": "soap"})
    service_id = svc.json()["id"]
    spec = {
        "params": [{"name": "kwota", "in": "body", "required": True}],
        "success": {"status": 200, "body": {"kwota": "{{request.body.kwota}}"}},
    }
    await client.post(
        f"/api/services/{service_id}/endpoints",
        json={"method": "POST", "path": "pobierzFakture", "spec": spec},
    )
    envelope = (
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="urn:freerest"><soap:Body>'
        "<ns:pobierzFakture><ns:kwota>100</ns:kwota></ns:pobierzFakture>"
        "</soap:Body></soap:Envelope>"
    )
    resp = await client.post(
        "/soap/sap/faktury", content=envelope, headers={"content-type": "text/xml"}
    )
    assert resp.status_code == 200
    assert "100" in resp.text
    assert "pobierzFaktureResponse" in resp.text
    assert resp.headers["content-type"].startswith("text/xml")


async def test_soap_zla_koperta_to_fault_xml(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "SAP"})
    svc = await client.post("/api/systems/sap/services", json={"slug": "faktry", "type": "soap"})
    assert svc.status_code == 200
    resp = await client.post(
        "/soap/sap/faktry", content="to nie jest xml", headers={"content-type": "text/xml"}
    )
    assert resp.status_code == 400
    assert resp.headers["content-type"].startswith("text/xml")
    assert "soap:Fault" in resp.text
    assert "soap.bad_envelope" in resp.text


async def test_soap_walidacja_zwraca_fault_nie_json(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "SAP"})
    svc = await client.post("/api/systems/sap/services", json={"slug": "fakture", "type": "soap"})
    service_id = svc.json()["id"]
    spec = {
        "params": [{"name": "kwota", "in": "body", "required": True}],
        "success": {"status": 200, "body": {"ok": True}},
    }
    await client.post(
        f"/api/services/{service_id}/endpoints",
        json={"method": "POST", "path": "rc", "spec": spec},
    )
    envelope = (
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="urn:freerest"><soap:Body>'
        "<ns:rc><ns:inne>x</ns:inne></ns:rc>"
        "</soap:Body></soap:Envelope>"
    )
    resp = await client.post(
        "/soap/sap/fakture", content=envelope, headers={"content-type": "text/xml"}
    )
    assert resp.status_code == 400
    assert resp.headers["content-type"].startswith("text/xml")
    assert "soap:Fault" in resp.text
    assert "brak parametru: kwota" in resp.text


async def test_sciezka_paczka_mock_logi_eventu_i_kolejki(client: AsyncClient) -> None:
    """Pełna ścieżka: instalacja paczki startowej -> request do mocka -> ten sam payload w logu eventów i kolejki."""
    inst = await client.post("/api/packages/klienty/install")
    assert inst.status_code == 200
    resp = await client.post(
        "/mock/klienty/klienty/customers",
        json={"firstName": "Zofia", "lastName": "Test", "pesel": "59030311122"},
        headers={"x-api-key": "klienty-klucz"},
    )
    assert resp.status_code == 201
    created = resp.json()
    events = (await client.get("/api/topics/klient-operacje/events")).json()
    assert events[0]["payload"] == {"typ": "utworzono", "id": created["id"]}
    msgs = (await client.get("/api/queues/klienty-komunikaty/messages")).json()
    assert msgs[0]["payload"] == {"typ": "utworzono", "id": created["id"]}


async def test_activity_kto_jest_podlaczony(client: AsyncClient) -> None:
    """W1: żądanie do mocka i publikacja na kanał systemu są widoczne w aktywności."""
    await client.post("/api/systems", json={"name": "Widok"})
    svc = await client.post("/api/systems/widok/services", json={"slug": "echo"})
    service_id = svc.json()["id"]
    await client.post(
        f"/api/services/{service_id}/endpoints",
        json={
            "method": "GET",
            "path": "/ping",
            "spec": {"success": {"status": 200, "body": {"ok": True}}},
        },
    )
    await client.post("/api/topics", json={"slug": "widok-eventy", "system": "widok"})
    resp = await client.get("/mock/widok/echo/ping")
    assert resp.status_code == 200
    await client.post(
        "/api/topics/widok-eventy/publish",
        json={"payload": {"x": 1}, "source": "klient-zewn."},
    )
    act = (await client.get("/api/systems/widok/activity")).json()
    rest_items = [i for i in act if i["kind"] == "rest"]
    assert rest_items[0]["target"] == "GET /ping"
    assert rest_items[0]["status"] == 200
    assert rest_items[0]["client"] == "127.0.0.1"
    kafka_items = [i for i in act if i["kind"] == "kafka"]
    assert kafka_items[0]["client"] == "klient-zewn."
    assert kafka_items[0]["target"] == "widok-eventy"
    # wpis z innego kanału nie wchodzi do aktywności tego systemu
    await client.post("/api/topics", json={"slug": "obce-eventy"})
    await client.post("/api/topics/obce-eventy/publish", json={"payload": {}})
    act2 = (await client.get("/api/systems/widok/activity")).json()
    assert all(i["target"] != "obce-eventy" for i in act2)
    # konsumenci kanałów (grupa Kafki, konsument kolejki) też są „podłączeni”
    await client.get("/api/topics/widok-eventy/consume?group=raporty&client=app-r")
    await client.post("/api/queues", json={"slug": "widok-q", "system": "widok"})
    await client.post("/api/queues/widok-q/consume", json={"consumer": "w1", "client": "app-w"})
    act3 = (await client.get("/api/systems/widok/activity")).json()
    kinds = {(i["kind"], i["client"], i["target"]) for i in act3}
    assert ("kafka-consumer", "raporty (app-r)", "widok-eventy") in kinds
    assert ("rabbit-consumer", "w1 (app-w)", "widok-q") in kinds


async def test_activity_paginuje_limit_i_offset(client: AsyncClient) -> None:
    """„Kto się łączy” ma strony: `limit`/`offset` to kolejne okna logu (przycisk „Pokaż więcej”)."""
    await client.post("/api/systems", json={"name": "Paging"})
    svc = await client.post("/api/systems/paging/services", json={"slug": "echo"})
    service_id = svc.json()["id"]
    await client.post(
        f"/api/services/{service_id}/endpoints",
        json={
            "method": "GET",
            "path": "/ping",
            "spec": {"success": {"status": 200, "body": {"ok": True}}},
        },
    )
    for _ in range(5):
        assert (await client.get("/mock/paging/echo/ping")).status_code == 200
    p1 = (await client.get("/api/systems/paging/activity", params={"limit": 2, "offset": 0})).json()
    p2 = (await client.get("/api/systems/paging/activity", params={"limit": 2, "offset": 2})).json()
    p3 = (await client.get("/api/systems/paging/activity", params={"limit": 2, "offset": 4})).json()
    assert len(p1) == 2 and len(p2) == 2 and len(p3) == 1
    # strony są po sobie od najnowszej: strona 1 ≥ strona 2 ≥ strona 3
    assert p1[0]["at"] >= p2[0]["at"] >= p3[0]["at"]
    # bez parametrów całość (limit domyślny)
    assert len((await client.get("/api/systems/paging/activity")).json()) == 5


async def test_soap_regula_z_cialem_to_koperta_bledy_jako_fault(client: AsyncClient) -> None:
    """Reguła negatywna z własnym ciałem i statusem 200 to decyzja biznesowa (koperta
    sukcesu), a reguła bez ciała (500) to koperta Fault — nigdy JSON."""
    await client.post("/api/systems", json={"name": "Decyzje"})
    svc = await client.post(
        "/api/systems/decyzje/services", json={"slug": "rozetr", "type": "soap"}
    )
    service_id = svc.json()["id"]
    spec = {
        "negatives": [
            {
                "when": {"op": "eq", "src": "body", "field": "typ", "value": "odmowa"},
                "status": 200,
                "code": "dec.odmowa",
                "body": {"decision": "odmowa", "powod": "lista"},
            },
            {
                "when": {"op": "eq", "src": "body", "field": "typ", "value": "awaria"},
                "status": 500,
                "code": "dec.awaria",
                "message": "Awaria systemu decyzji.",
            },
        ],
        "success": {"status": 200, "body": {"decision": "akceptuj"}},
    }
    await client.post(
        f"/api/services/{service_id}/endpoints",
        json={"method": "POST", "path": "dec", "spec": spec},
    )

    def koperta(typ: str) -> str:
        return (
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
            'xmlns:ns="urn:freerest"><soap:Body>'
            f"<ns:dec><ns:typ>{typ}</ns:typ></ns:dec>"
            "</soap:Body></soap:Envelope>"
        )

    resp = await client.post(
        "/soap/decyzje/rozetr",
        content=koperta("odmowa"),
        headers={"content-type": "text/xml"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/xml")
    assert "soap:Fault" not in resp.text
    assert "<ns:decision>odmowa</ns:decision>" in resp.text
    assert "<ns:powod>lista</ns:powod>" in resp.text

    resp = await client.post(
        "/soap/decyzje/rozetr",
        content=koperta("awaria"),
        headers={"content-type": "text/xml"},
    )
    assert resp.status_code == 500
    assert resp.headers["content-type"].startswith("text/xml")
    assert "soap:Fault" in resp.text
    assert "Awaria systemu decyzji. (dec.awaria)" in resp.text
