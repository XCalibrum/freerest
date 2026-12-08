"""Testy folderów: tworzenie po rodzaju, unikalność w obrębie rodzaju, zdejmowanie z zasobów."""

from httpx import AsyncClient


async def test_folder_systemu_listowany_po_rodzaju(client: AsyncClient) -> None:
    resp = await client.post("/api/folders", json={"kind": "system", "name": "Płatności"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["slug"] == "platnosci"
    assert resp.json()["kind"] == "system"
    resp = await client.get("/api/folders", params={"kind": "system"})
    assert [f["slug"] for f in resp.json()] == ["platnosci"]
    # ten sam klucz w innym rodzaju nie przeszkadza
    resp = await client.post("/api/folders", json={"kind": "object", "name": "Płatności"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["kind"] == "object"
    # topiki i kolejki nie mają folderów (żyją w systemie)
    for kind in ("topic", "queue"):
        resp = await client.post("/api/folders", json={"kind": kind, "name": "X"})
        assert resp.status_code == 400


async def test_dubel_w_rodzaju_i_zly_rodzaj(client: AsyncClient) -> None:
    await client.post("/api/folders", json={"kind": "system", "name": "Bank"})
    resp = await client.post("/api/folders", json={"kind": "system", "name": "Bank"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "folders.slug_taken"
    resp = await client.post("/api/folders", json={"kind": "macki", "name": "X"})
    assert resp.status_code == 400


async def test_wskazanie_i_zdjecie_foldera_z_systemu(client: AsyncClient) -> None:
    created = await client.post("/api/folders", json={"kind": "system", "name": "Kanały"})
    slug = created.json()["slug"]
    folder_id = created.json()["id"]
    resp = await client.post("/api/systems", json={"name": "Banki", "folder": slug})
    assert resp.status_code == 200, resp.text
    assert resp.json()["folder"] == slug
    await client.delete(f"/api/folders/{folder_id}")
    resp = await client.get("/api/systems/banki")
    assert resp.json()["folder"] == ""


async def test_kolor_z_palety(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/folders", json={"kind": "object", "name": "X", "color": "bakłażan"}
    )
    assert resp.status_code == 400


async def test_folder_ma_rodzica_a_widmo_odpada(client: AsyncClient) -> None:
    parent = await client.post("/api/folders", json={"kind": "system", "name": "Bank"})
    assert parent.json()["parent"] == ""
    resp = await client.post(
        "/api/folders",
        json={"kind": "system", "name": "Oddział", "parent": parent.json()["slug"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["parent"] == "bank"
    resp = await client.post(
        "/api/folders", json={"kind": "system", "name": "Sierota", "parent": "widmo"}
    )
    assert resp.status_code == 404


async def test_folder_nie_wejdzie_w_petle(client: AsyncClient) -> None:
    created = await client.post("/api/folders", json={"kind": "system", "name": "A"})
    body = created.json()
    resp = await client.put(f"/api/folders/{body['id']}", json={"parent": body["slug"]})
    assert resp.status_code == 400
    child = await client.post(
        "/api/folders", json={"kind": "system", "name": "B", "parent": body["slug"]}
    )
    assert child.status_code == 200
    # wciśnięcie A pod B zamknęłoby pętlę A→B→A
    resp = await client.put(f"/api/folders/{body['id']}", json={"parent": child.json()["slug"]})
    assert resp.status_code == 400


async def test_usuniecie_rodzica_przenosi_podfoldery_wyzej(client: AsyncClient) -> None:
    parent = await client.post("/api/folders", json={"kind": "system", "name": "Góra"})
    child = await client.post(
        "/api/folders", json={"kind": "system", "name": "Dół", "parent": "gora"}
    )
    assert child.json()["parent"] == "gora"
    resp = await client.delete(f"/api/folders/{parent.json()['id']}")
    assert resp.status_code == 200
    listed = (await client.get("/api/folders", params={"kind": "system"})).json()
    assert [f["parent"] for f in listed if f["slug"] == "dol"] == [""]


async def test_folder_lacznikow_zdejmowany_przy_usunieciu(client: AsyncClient) -> None:
    folder = (await client.post("/api/folders", json={"kind": "connector", "name": "CRM"})).json()
    body = {
        "name": "Łącznik",
        "folder": "crm",
        "exposure": {"kind": "rest", "method": "POST", "path": "/x"},
        "target": {"kind": "rest", "base_url": "http://c.local"},
    }
    assert (await client.post("/api/connectors", json=body)).status_code == 201
    assert (await client.delete(f"/api/folders/{folder['id']}")).status_code == 200
    assert (await client.get("/api/connectors/lacznik")).json()["folder"] == ""
