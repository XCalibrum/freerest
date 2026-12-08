"""Testy modułu objects przez API."""

from httpx import AsyncClient


async def test_utworzenie_obiektu_i_pola(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/objects",
        json={
            "key": "klient",
            "name": "Klient",
            "fields": [
                {
                    "key": "pesel",
                    "label": "PESEL",
                    "type": "text",
                    "required": True,
                    "unique": True,
                    "masked": True,
                },
            ],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["key"] == "klient"
    assert body["fields"][0]["masked"] is True


async def test_dubelt_klucza_obiektu_odmowiona(client: AsyncClient) -> None:
    await client.post("/api/objects", json={"key": "klient", "name": "K"})
    resp = await client.post("/api/objects", json={"key": "klient", "name": "K2"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "objects.key_taken"


async def test_rekord_walidacja_unikalnosc_i_maskowanie(client: AsyncClient) -> None:
    await client.post(
        "/api/objects",
        json={
            "key": "klient",
            "name": "K",
            "fields": [
                {
                    "key": "pesel",
                    "label": "PESEL",
                    "required": True,
                    "unique": True,
                    "masked": True,
                },
                {"key": "wiek", "type": "number"},
            ],
        },
    )
    resp = await client.post("/api/objects/klient/records", json={"wiek": "30"})
    assert resp.status_code == 400  # brak wymaganego pesel
    assert "PESEL" in resp.json()["error"]["issues"][0]

    resp = await client.post(
        "/api/objects/klient/records", json={"pesel": "12345678901", "wiek": "30"}
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["pesel"].endswith("8901") and resp.json()["data"][
        "pesel"
    ].startswith("*")

    resp = await client.post("/api/objects/klient/records", json={"pesel": "12345678901"})
    assert resp.status_code == 409  # unikat naruszony
    assert resp.json()["error"]["code"] == "objects.value_taken"

    resp = await client.get("/api/objects/klient/records")
    assert resp.status_code == 200
    assert len(resp.json()) == 1


async def test_referencja_wymaga_istniejacego_obiektu(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/objects",
        json={
            "key": "karta",
            "name": "Karta",
            "fields": [
                {"key": "wlasciciel", "type": "reference", "reference": "klient"},
            ],
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "objects.reference_missing"


async def test_pola_i_filtry_rekordow(client: AsyncClient) -> None:
    await client.post(
        "/api/objects",
        json={
            "key": "klient",
            "name": "K",
            "fields": [
                {"key": "status", "type": "choice", "options": ["aktywny", "zablokowany"]},
            ],
        },
    )
    await client.post("/api/objects/klient/records", json={"status": "aktywny"})
    await client.post("/api/objects/klient/records", json={"status": "zablokowany"})
    resp = await client.get("/api/objects/klient/records?status=zablokowany")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    resp = await client.get("/api/objects?q=kli")
    assert len(resp.json()) == 1


async def test_wykaz_obiektow_szukanie_i_stronicowanie(client: AsyncClient) -> None:
    for i in range(5):
        await client.post("/api/objects", json={"key": f"towar{i}", "name": f"Towar {i}"})
    await client.post("/api/objects", json={"key": "klient", "name": "Klient"})
    found = (
        await client.get("/api/objects", params={"q": "TOWAR", "limit": 2, "offset": 1})
    ).json()
    assert [o["key"] for o in found] == ["towar1", "towar2"]
    by_name = (await client.get("/api/objects", params={"q": "klie"})).json()
    assert [o["key"] for o in by_name] == ["klient"]
    assert len((await client.get("/api/objects")).json()) == 6


async def test_wykaz_obiektow_bez_przypietych_do_systemu(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "sklep"})
    created = await client.post(
        "/api/objects", json={"key": "a", "name": "A", "systems": ["sklep"]}
    )
    assert created.status_code == 200, created.text
    await client.post("/api/objects", json={"key": "b", "name": "B"})
    rest = (await client.get("/api/objects", params={"exclude_system": "sklep"})).json()
    assert [o["key"] for o in rest] == ["b"]
    mine = (await client.get("/api/objects", params={"system": "sklep", "limit": 10})).json()
    assert [o["key"] for o in mine] == ["a"]


async def test_rekordy_stronicowane(client: AsyncClient) -> None:
    await client.post(
        "/api/objects",
        json={"key": "pozycja", "name": "Pozycja", "fields": [{"key": "nr", "type": "number"}]},
    )
    for i in range(5):
        await client.post("/api/objects/pozycja/records", json={"nr": i})
    page = (await client.get("/api/objects/pozycja/records?limit=2&offset=2")).json()
    assert len(page) == 2
    rest = (await client.get("/api/objects/pozycja/records?limit=10&offset=4")).json()
    assert len(rest) == 1


async def test_wyszukiwanie_rekordow_do_lookupu(client: AsyncClient) -> None:
    await client.post(
        "/api/objects",
        json={
            "key": "firma",
            "name": "Firma",
            "fields": [
                {"key": "nazwa", "type": "text"},
                {"key": "nip", "type": "text", "masked": True},
            ],
        },
    )
    acme = (
        await client.post("/api/objects/firma/records", json={"nazwa": "ACME", "nip": "123"})
    ).json()
    await client.post("/api/objects/firma/records", json={"nazwa": "Globex", "nip": "456"})
    found = (await client.get("/api/objects/firma/records", params={"q": "acm"})).json()
    assert [r["id"] for r in found] == [acme["id"]]
    # pole maskowane nie jest przeszukiwane
    assert (await client.get("/api/objects/firma/records", params={"q": "456"})).json() == []
    one = (await client.get(f"/api/objects/records/{acme['id']}")).json()
    assert one["data"]["nazwa"] == "ACME"


async def test_obiekty_w_folderze_i_liczniki_folderow(client: AsyncClient) -> None:
    await client.post("/api/objects", json={"key": "a", "name": "A", "folder": "kyc"})
    await client.post("/api/objects", json={"key": "b", "name": "B", "folder": "kyc"})
    await client.post("/api/objects", json={"key": "c", "name": "C"})
    root = (await client.get("/api/objects", params={"folder": ""})).json()
    assert [o["key"] for o in root] == ["c"]
    assert (await client.get("/api/objects/folder-counts")).json() == {"kyc": 2}
