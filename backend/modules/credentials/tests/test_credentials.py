"""Testy sejfu poświadczeń (R17): sekret tylko do zapisu, walidacja per rodzaj, rotacja, blokada usunięcia."""

import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import modules.credentials as credentials
from app.core import db as dbmod
from modules.audit import AuditLog
from modules.credentials import Credential

BEARER = {"name": "Bank API", "kind": "bearer", "secret": {"token": "tajny-token-XYZ"}}


async def test_sekret_nie_wraca_z_api_i_nie_ma_go_jawnie_w_bazie(client: AsyncClient) -> None:
    resp = await client.post("/api/credentials", json=BEARER)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["has_secret"] is True
    assert "secret" not in body
    cred_id = body["id"]
    for url in ("/api/credentials", f"/api/credentials/{cred_id}"):
        assert "tajny-token-XYZ" not in (await client.get(url)).text
    resp = await client.put(
        f"/api/credentials/{cred_id}/secret", json={"secret": {"token": "nowy-token-ABC"}}
    )
    assert resp.status_code == 200
    assert "nowy-token-ABC" not in resp.text
    async with dbmod.holder.sessionmaker() as s:
        row = (await s.scalars(select(Credential))).one()
        assert "nowy-token-ABC" not in row.ciphertext
        logs = (await s.scalars(select(AuditLog))).all()
        assert {"credential.create", "credential.rotate"} <= {a.action for a in logs}
        assert all("token" not in json.dumps(a.details) for a in logs)


async def test_walidacja_pol_per_rodzaj(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/credentials", json={"name": "Basic", "kind": "basic", "secret": {"username": "u"}}
    )
    assert resp.status_code == 400
    assert any("secret.password" in i for i in resp.json()["error"]["issues"])
    resp = await client.post(
        "/api/credentials",
        json={
            "name": "OAuth",
            "kind": "oauth2_client_credentials",
            "secret": {"client_id": "a", "client_secret": "b"},
        },
    )
    assert resp.status_code == 400
    assert any("meta.token_url" in i for i in resp.json()["error"]["issues"])
    resp = await client.post(
        "/api/credentials", json={"name": "Inny", "kind": "kerberos", "secret": {}}
    )
    assert resp.status_code == 400
    resp = await client.post(
        "/api/credentials",
        json={"name": "Klucz", "kind": "api_key", "secret": {"value": "k"}, "meta": {}},
    )
    assert resp.status_code == 201
    assert resp.json()["meta"] == {"location": "header", "name": "X-API-Key"}


async def test_nazwa_unikalna_bez_wzgledu_na_wielkosc_liter(client: AsyncClient) -> None:
    assert (await client.post("/api/credentials", json=BEARER)).status_code == 201
    resp = await client.post("/api/credentials", json={**BEARER, "name": "BANK api"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "credentials.name_taken"


async def test_resolve_zwraca_sekret_a_repr_go_ukrywa(client: AsyncClient) -> None:
    cred_id = (await client.post("/api/credentials", json=BEARER)).json()["id"]
    async with dbmod.holder.sessionmaker() as s:
        resolved = await credentials.resolve(s, cred_id, context="test")
        await s.commit()
    assert resolved.secret == {"token": "tajny-token-XYZ"}
    assert "tajny-token-XYZ" not in repr(resolved)
    assert "tajny-token-XYZ" not in str(resolved)
    async with dbmod.holder.sessionmaker() as s:
        actions = [a.action for a in (await s.scalars(select(AuditLog))).all()]
    assert "credential.use" in actions


async def test_rotacja_zmienia_sekret_i_ustawia_date(client: AsyncClient) -> None:
    cred_id = (await client.post("/api/credentials", json=BEARER)).json()["id"]
    resp = await client.put(
        f"/api/credentials/{cred_id}/secret", json={"secret": {"token": "drugi"}}
    )
    assert resp.json()["rotated_at"]
    async with dbmod.holder.sessionmaker() as s:
        assert (await credentials.resolve(s, cred_id)).secret == {"token": "drugi"}


async def test_usuniecie_uzywanego_to_409(client: AsyncClient) -> None:
    cred_id = (await client.post("/api/credentials", json=BEARER)).json()["id"]

    async def uzywa(_s, cid: str) -> list[str]:
        return ["łącznik crm-klient"] if cid == cred_id else []

    credentials.set_usage_checks([uzywa])
    try:
        resp = await client.get(f"/api/credentials/{cred_id}")
        assert resp.json()["used_by"] == ["łącznik crm-klient"]
        resp = await client.delete(f"/api/credentials/{cred_id}")
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "credentials.in_use"
        assert resp.json()["error"]["issues"] == ["łącznik crm-klient"]
    finally:
        credentials.set_usage_checks([])
    assert (await client.delete(f"/api/credentials/{cred_id}")).status_code == 204
    assert (await client.get(f"/api/credentials/{cred_id}")).status_code == 404


async def test_kinds_i_zmiana_nazwy(client: AsyncClient) -> None:
    kinds = {k["kind"]: k for k in (await client.get("/api/credentials/kinds")).json()}
    assert set(kinds) == {"api_key", "bearer", "basic", "oauth2_client_credentials", "oauth2_jwt"}
    assert kinds["basic"]["secret_fields"] == ["password", "username"]
    cred_id = (await client.post("/api/credentials", json=BEARER)).json()["id"]
    resp = await client.patch(f"/api/credentials/{cred_id}", json={"name": "CRM", "folder": "x"})
    assert resp.json()["name"] == "CRM"
    assert resp.json()["folder"] == "x"


@pytest.mark.parametrize("kind", ["oauth2_jwt"])
async def test_jwt_wymaga_poprawnego_pem(client: AsyncClient, kind: str) -> None:
    resp = await client.post(
        "/api/credentials",
        json={
            "name": "JWT",
            "kind": kind,
            "secret": {"client_id": "c", "private_key": "to nie jest PEM"},
            "meta": {"token_url": "https://idp/token"},
        },
    )
    assert resp.status_code == 400
    assert any("private_key" in i for i in resp.json()["error"]["issues"])
