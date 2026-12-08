"""R18: klient wychodzący z ochroną SSRF (D34)."""

import httpx
import pytest

from app.core import outbound
from app.core.outbound import GuardedTransport, OutboundDenied, OutboundPolicy


def test_metadane_chmury_zawsze_odrzucone() -> None:
    for policy in (OutboundPolicy(), OutboundPolicy(allow_loopback=True)):
        with pytest.raises(OutboundDenied):
            policy.validate_url("http://169.254.169.254/latest/meta-data")
        with pytest.raises(OutboundDenied):
            policy.validate_url("http://[::ffff:169.254.169.254]/")


def test_localhost_dozwolony_domyslnie_i_odrzucony_bez_loopback() -> None:
    OutboundPolicy().validate_url("http://localhost:8300/mock/x")
    OutboundPolicy().validate_url("http://127.0.0.1:8300/")
    with pytest.raises(OutboundDenied):
        OutboundPolicy(allow_loopback=False).validate_url("http://localhost:8300/")
    with pytest.raises(OutboundDenied):
        OutboundPolicy(allow_loopback=False).validate_url("http://127.0.0.1/")


def test_domyslna_polityka_z_konfiguracji_pozwala_na_loopback() -> None:
    policy = outbound.policy_from_settings()
    assert policy.allow_loopback is True
    policy.validate_url("http://127.0.0.1:9/")


def test_zakazane_sieci_schemat_i_login_w_adresie() -> None:
    with pytest.raises(OutboundDenied):
        OutboundPolicy(deny_cidrs=("10.0.0.0/8",)).validate_url("http://10.1.2.3/")
    with pytest.raises(OutboundDenied):
        OutboundPolicy().validate_url("ftp://example.com/")
    with pytest.raises(OutboundDenied):
        OutboundPolicy().validate_url("http://user:pass@example.com/")


async def test_guarded_transport_blokuje_przed_wyslaniem() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True})

    guarded = GuardedTransport(OutboundPolicy(), inner=httpx.MockTransport(handler))
    async with httpx.AsyncClient(transport=guarded) as client:
        resp = await client.get("http://127.0.0.1:1/ping")
        assert resp.json() == {"ok": True}
        with pytest.raises(OutboundDenied):
            await client.get("http://169.254.169.254/")
    assert len(sent) == 1


async def test_klient_modulu_uzywa_podmienionego_transportu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(outbound, "transport", httpx.MockTransport(lambda _r: httpx.Response(204)))
    async with outbound.client(timeout=1) as client:
        assert (await client.get("http://c.local/x")).status_code == 204
        assert client.follow_redirects is False
