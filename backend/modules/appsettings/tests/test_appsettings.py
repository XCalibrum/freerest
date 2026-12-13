"""Ustawienia aplikacji: host publiczny z bazy zastępuje localhosta i nazwę komputera w adresach."""

import pytest
from httpx import AsyncClient

from app.core import config
from app.core.config import advertised_host, get_settings, public_host


@pytest.fixture(autouse=True)
def _reset_override():
    """Nadpisanie hosta to stan globalny: każdy test zaczyna i kończy z pustą wartością."""
    config.set_public_host("")
    yield
    config.set_public_host("")


async def test_get_zwraca_pustego_hosta_i_nazwe_komputera(client: AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr("socket.gethostname", lambda: "freerest-01")
    resp = await client.get("/api/settings")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"public_host": "", "effective_host": "freerest-01"}
    assert public_host() == ""


async def test_put_zapisuje_hosta_i_nadpisuje_nazwe_komputera(
    client: AsyncClient, monkeypatch
) -> None:
    monkeypatch.setattr("socket.gethostname", lambda: "freerest-01")
    resp = await client.put("/api/settings", json={"public_host": " freerest.lan "})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"public_host": "freerest.lan", "effective_host": "freerest.lan"}
    assert public_host() == "freerest.lan"
    assert advertised_host() == "freerest.lan"
    resp = await client.get("/api/settings")
    assert resp.json()["public_host"] == "freerest.lan"


async def test_put_odrzuca_adres_z_scheme_i_portem(client: AsyncClient) -> None:
    resp = await client.put("/api/settings", json={"public_host": "http://freerest.lan:8300"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "app.validation"


async def test_pusty_host_fallback_do_zmiennej_srodowiskowej(
    client: AsyncClient, monkeypatch
) -> None:
    monkeypatch.setattr(get_settings(), "public_host", "env.host")
    resp = await client.put("/api/settings", json={"public_host": "ui.host"})
    assert resp.status_code == 200, resp.text
    resp = await client.put("/api/settings", json={"public_host": ""})
    assert resp.status_code == 200, resp.text
    assert resp.json()["effective_host"] == "env.host"
    assert public_host() == "env.host"


async def test_nadpisanie_z_bazy_wygrywa_ze_srodowiskiem(client: AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "public_host", "env.host")
    resp = await client.put("/api/settings", json={"public_host": "ui.host"})
    assert resp.status_code == 200, resp.text
    assert public_host() == "ui.host"
    assert advertised_host() == "ui.host"
