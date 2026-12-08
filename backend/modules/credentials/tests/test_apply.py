"""R18: nakładanie poświadczeń na żądanie (MockTransport liczy wywołania)."""

import base64

import httpx
import pytest

from modules.credentials import (
    CredentialApplyError,
    ResolvedCredential,
    TokenCache,
    apply_credential,
)


def _cred(kind: str, secret: dict, meta: dict | None = None) -> ResolvedCredential:
    return ResolvedCredential(id="c1", name="x", kind=kind, secret=secret, meta=meta or {})


async def _apply(cred, client: httpx.AsyncClient, cache: TokenCache | None = None):
    return await apply_credential({"headers": {"Accept": "application/json"}}, cred, client, cache)


async def test_api_key_w_naglowku_i_w_query() -> None:
    async with httpx.AsyncClient() as client:
        cred = _cred("api_key", {"value": "K1"}, {"location": "header", "name": "X-Key"})
        kw = await _apply(cred, client)
        assert kw["headers"] == {"Accept": "application/json", "X-Key": "K1"}
        cred = _cred("api_key", {"value": "K2"}, {"location": "query", "name": "key"})
        kw = await _apply(cred, client)
        assert kw["params"] == {"key": "K2"}
        assert "key" not in kw["headers"]


async def test_bearer_i_basic() -> None:
    async with httpx.AsyncClient() as client:
        kw = await _apply(_cred("bearer", {"token": "T"}), client)
        assert kw["headers"]["Authorization"] == "Bearer T"
        kw = await _apply(_cred("basic", {"username": "jan", "password": "p@ss"}), client)
        expected = base64.b64encode(b"jan:p@ss").decode()
        assert kw["headers"]["Authorization"] == f"Basic {expected}"


async def test_brak_poswiadczenia_nic_nie_zmienia() -> None:
    async with httpx.AsyncClient() as client:
        assert await apply_credential({"headers": {}}, None, client) == {"headers": {}}


async def test_oauth2_token_pobrany_raz_i_uzyty_ponownie() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"access_token": "AT-1", "expires_in": 3600})

    cred = _cred(
        "oauth2_client_credentials",
        {"client_id": "cid", "client_secret": "cs"},
        {"token_url": "https://idp.local/token", "scope": "read"},
    )
    cache = TokenCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        for _ in range(3):
            kw = await _apply(cred, client, cache)
            assert kw["headers"]["Authorization"] == "Bearer AT-1"
    assert len(calls) == 1
    body = calls[0].content.decode()
    assert "grant_type=client_credentials" in body
    assert "scope=read" in body


async def test_oauth2_odrzucony_to_blad_domenowy() -> None:
    cred = _cred(
        "oauth2_client_credentials",
        {"client_id": "cid", "client_secret": "zle"},
        {"token_url": "https://idp.local/token"},
    )
    transport = httpx.MockTransport(lambda _r: httpx.Response(401))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(CredentialApplyError) as exc:
            await _apply(cred, client, TokenCache())
    assert exc.value.code == "credentials.oauth_rejected"
    assert exc.value.status == 502
