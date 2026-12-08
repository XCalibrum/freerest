"""Odpowiedzi negatywne: tryb „błędny request”, własne ciało awarii, szablon błędów usługi,
reguły walidacji pól obiektu w odpowiedzi mocka i opóźnienie z jednostką."""

import time

from httpx import AsyncClient

from modules.runtime.interp import parse_delay_seconds


async def _sklep(client: AsyncClient, fields: list[dict] | None = None) -> dict:
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post(
        "/api/objects",
        json={"key": "towar", "systems": ["sklep"], "fields": fields or [{"key": "n"}]},
    )
    return (await client.get("/api/objects/towar/exposure?system=sklep")).json()


async def test_bledny_request_400_z_wlasnym_cialem(client: AsyncClient) -> None:
    exp = await _sklep(client)
    sid = exp["rest"]["service_id"]
    svc = (
        await client.put(
            f"/api/services/{sid}/fault",
            json={
                "fault_mode": "bad_request",
                "fault_body": '{"ok": false, "kod": "{{error.code}}", "status": "{{error.status}}"}',
            },
        )
    ).json()
    assert (svc["fault_status"], svc["fault_code"]) == (400, "service.bad_request")
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 400
    assert resp.json() == {"ok": False, "kod": "service.bad_request", "status": 400}


async def test_awaria_endpointu_z_wlasnym_cialem(client: AsyncClient) -> None:
    exp = await _sklep(client)
    ep = exp["rest"]["endpoints"][0]
    resp = await client.put(
        f"/api/endpoints/{ep['id']}/fault",
        json={"mode": "bad_request", "status": 422, "body": '{"blad": "{{error.message}}"}'},
    )
    assert resp.status_code == 200, resp.text
    resp = await client.request(
        ep["method"], f"/mock/sklep/towar-rest{ep['path'].replace('{id}', 'x')}"
    )
    assert resp.status_code == 422
    assert resp.json() == {"blad": "Niepoprawne żądanie."}


async def test_szablon_bledow_uslugi_i_reguly_pol(client: AsyncClient) -> None:
    exp = await _sklep(
        client,
        [
            {
                "key": "kod",
                "rules": {"pattern": "[A-Z]{3}", "message": "{{label}}: zły kod {{value}}"},
            },
            {"key": "ilosc", "type": "number", "rules": {"min": 1, "max": 10}},
        ],
    )
    assert exp["rest"]
    # szablon błędów ustawia się na własnej usłudze (usługa obiektu jest tylko do podglądu)
    await client.post("/api/systems/sklep/services", json={"slug": "api", "type": "rest"})
    svc = next(
        s for s in (await client.get("/api/systems/sklep/services")).json() if s["slug"] == "api"
    )
    resp = await client.put(
        f"/api/services/{svc['id']}",
        json={
            "error_template": '{"status": "ERR", "info": "{{error.message}}", "lista": "{{error.issues}}"}'
        },
    )
    assert resp.status_code == 200, resp.text
    await client.post(
        f"/api/services/{svc['id']}/endpoints",
        json={
            "method": "POST",
            "path": "/towary",
            "spec": {
                "behavior": {
                    "kind": "create",
                    "object": "towar",
                    "map": {"kod": "{{request.body.kod}}", "ilosc": "{{request.body.ilosc}}"},
                },
                "success": {"status": 201},
            },
        },
    )
    resp = await client.post("/mock/sklep/api/towary", json={"kod": "ab", "ilosc": 20})
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["status"] == "ERR"
    assert body["info"] == "Dane nie przeszły walidacji."
    assert "kod: zły kod ab" in body["lista"]
    assert any("≤ 10" in i for i in body["lista"])
    ok = await client.post("/mock/sklep/api/towary", json={"kod": "ABC", "ilosc": 3})
    assert ok.status_code == 201, ok.text


async def test_reguly_pol_w_api_rekordow(client: AsyncClient) -> None:
    await client.post(
        "/api/objects",
        json={
            "key": "osoba",
            "fields": [{"key": "imie", "rules": {"min_length": 2, "max_length": 5}}],
        },
    )
    obj = (await client.get("/api/objects/osoba")).json()
    assert obj["fields"][0]["rules"] == {"min_length": 2, "max_length": 5}
    resp = await client.post("/api/objects/osoba/records", json={"imie": "A"})
    assert resp.status_code == 400
    assert "co najmniej 2" in resp.json()["error"]["issues"][0]
    # zmiana reguł jednego pola przez PUT obiektu
    await client.put(f"/api/objects/{obj['id']}", json={"fields": [{"key": "imie", "rules": {}}]})
    assert (await client.post("/api/objects/osoba/records", json={"imie": "A"})).status_code == 200


async def test_zla_regula_odrzucona(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/objects", json={"key": "x", "fields": [{"key": "a", "rules": {"pattern": "("}}]}
    )
    assert resp.status_code == 400


def test_opoznienie_z_jednostka() -> None:
    assert parse_delay_seconds("2s") == 2.0
    assert parse_delay_seconds("1,5 s") == 1.5
    assert parse_delay_seconds("250ms") == 0.25
    assert parse_delay_seconds("300") == 0.3
    assert 1.0 <= parse_delay_seconds("1-3s") <= 3.0
    assert parse_delay_seconds("nie wiem") == 0.0


async def test_opoznienie_endpointu_czeka(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "Wolny"})
    await client.post("/api/systems/wolny/services", json={"slug": "api", "type": "rest"})
    svc = (await client.get("/api/systems/wolny/services")).json()[0]
    await client.post(
        f"/api/services/{svc['id']}/endpoints",
        json={"method": "GET", "path": "/ping", "spec": {"delay": "0.3s"}},
    )
    start = time.perf_counter()
    resp = await client.get("/mock/wolny/api/ping")
    assert resp.status_code == 200
    assert time.perf_counter() - start >= 0.28


async def test_zmiana_nazwy_api_systemu_zapisuje_sie(client: AsyncClient) -> None:
    sys_ = (await client.post("/api/systems", json={"name": "Stary"})).json()
    resp = await client.put(f"/api/systems/{sys_['id']}", json={"slug": "nowy"})
    assert resp.status_code == 200
    assert (await client.get("/api/systems/nowy")).json()["id"] == sys_["id"]
    listed = (await client.get("/api/systems")).json()
    assert [s["slug"] for s in listed] == ["nowy"]
    assert listed[0]["summary"] == {"rest": 0, "soap": 0, "kafka": 0, "rabbit": 0}


async def test_crud_szuka_rekordu_po_polu_identyfikatorze(client: AsyncClient) -> None:
    exp = await _sklep(client, [{"key": "nip", "unique": True}, {"key": "nazwa"}])
    obj = (await client.get("/api/objects/towar")).json()
    resp = await client.put(f"/api/objects/{obj['id']}", json={"id_field": "nip"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["id_field"] == "nip"
    created = await client.post("/mock/sklep/towar-rest/towar", json={"nip": "123", "nazwa": "A"})
    assert created.status_code == 201, created.text
    got = await client.get("/mock/sklep/towar-rest/towar/123")
    assert got.status_code == 200, got.text
    assert got.json()["nazwa"] == "A"
    # z identyfikatorem odpowiedź nie niesie wewnętrznego id
    assert "id" not in created.json() and "id" not in got.json()
    # wewnętrzne id rekordu nadal działa w adresie
    rec_id = (await client.get("/api/objects/towar/records")).json()[0]["id"]
    assert (await client.get(f"/mock/sklep/towar-rest/towar/{rec_id}")).status_code == 200
    upd = await client.put("/mock/sklep/towar-rest/towar/123", json={"nazwa": "B"})
    assert upd.json()["nazwa"] == "B"
    deleted = await client.delete("/mock/sklep/towar-rest/towar/123")
    assert deleted.status_code == 200 and deleted.json()["id"] == "123"
    assert (await client.get("/mock/sklep/towar-rest/towar/123")).status_code == 404
    assert exp["rest"]
    bad = await client.put(f"/api/objects/{obj['id']}", json={"id_field": "brak"})
    assert bad.status_code == 400


async def test_crud_szuka_rekord_zlozonym_adresem_po_polach_wyszukiwalnych(
    client: AsyncClient,
) -> None:
    exp = await _sklep(
        client,
        [
            {"key": "kod", "searchable": True},
            {"key": "nazwa", "searchable": True},
            {"key": "uwaga"},
        ],
    )
    obj = (await client.get("/api/objects/towar")).json()
    assert obj["fields"][0]["searchable"] is True
    assert obj["fields"][2].get("searchable") is not True
    c1 = await client.post(
        "/mock/sklep/towar-rest/towar", json={"kod": "80-100", "nazwa": "Kowalski"}
    )
    assert c1.status_code == 201, c1.text
    c2 = await client.post("/mock/sklep/towar-rest/towar", json={"kod": "80-100", "nazwa": "Nowak"})
    assert c2.status_code == 201, c2.text
    # pełny złożony adres /{kod}/{nazwa}
    got = await client.get("/mock/sklep/towar-rest/towar/80-100/Kowalski")
    assert got.status_code == 200, got.text
    assert got.json()["nazwa"] == "Kowalski"
    # pierwsza wartość to pierwsze pole-search, druga drugie
    got = await client.get("/mock/sklep/towar-rest/towar/80-100/Nowak")
    assert got.json()["nazwa"] == "Nowak"
    # zamieniona kolejność nie pasuje → wewnętrzne id nie istnieje → 404
    miss = await client.get("/mock/sklep/towar-rest/towar/Kowalski/80-100")
    assert miss.status_code == 404
    # wewnętrrzne id działa dalej
    assert (await client.get(f"/mock/sklep/towar-rest/towar/{c1.json()['id']}")).status_code == 200
    # PUT i DELETE po złożonym adresie
    upd = await client.put("/mock/sklep/towar-rest/towar/80-100/Kowalski", json={"uwaga": "ok"})
    assert upd.status_code == 200, upd.text
    assert upd.json()["uwaga"] == "ok"
    assert (await client.delete("/mock/sklep/towar-rest/towar/80-100/Kowalski")).status_code == 200
    assert (await client.get("/mock/sklep/towar-rest/towar/80-100/Kowalski")).status_code == 404
    assert exp["rest"]


async def test_picklista_zamknieta_i_otwarta(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/objects",
        json={
            "key": "zgl",
            "fields": [
                {"key": "status", "type": "choice", "options": ["NOWE", "ZAMK", "NOWE", " "]}
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    obj = resp.json()
    assert obj["fields"][0]["options"] == ["NOWE", "ZAMK"]
    assert obj["fields"][0]["restricted"] is True
    assert (
        await client.post("/api/objects/zgl/records", json={"status": "INNE"})
    ).status_code == 400
    # otwarta: lista to podpowiedź
    await client.put(
        f"/api/objects/{obj['id']}", json={"fields": [{"key": "status", "restricted": False}]}
    )
    assert (
        await client.post("/api/objects/zgl/records", json={"status": "INNE"})
    ).status_code == 200
    # zamknięta bez kluczy nie przejdzie
    bad = await client.put(
        f"/api/objects/{obj['id']}",
        json={"fields": [{"key": "status", "options": [], "restricted": True}]},
    )
    assert bad.status_code == 400
