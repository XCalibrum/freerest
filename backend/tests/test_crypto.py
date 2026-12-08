"""R17a: szyfrowanie AES-256-GCM i klucz instalacji (D33)."""

import json

import pytest

from app.core import crypto
from app.core.config import KEY_FILE, Settings

KEY_A = "a" * 40
KEY_B = "b" * 40


def test_seal_unseal_round_trip():
    crypto.configure(KEY_A)
    sealed = crypto.seal({"token": "tajne-haslo-123"}, context="cred-1")
    assert crypto.is_sealed(sealed)
    assert "tajne-haslo-123" not in json.dumps(sealed)
    assert crypto.unseal(sealed, context="cred-1") == {"token": "tajne-haslo-123"}


def test_unseal_inny_kontekst_nie_odszyfruje():
    crypto.configure(KEY_A)
    sealed = crypto.seal("sekret", context="cred-1")
    with pytest.raises(ValueError):
        crypto.unseal(sealed, context="cred-2")


def test_unseal_wartosc_jawna_bez_zmian():
    assert crypto.unseal("jawne") == "jawne"


def test_rotacja_z_kluczem_poprzednim():
    crypto.configure(KEY_A)
    old = crypto.seal("sekret", context="c")
    crypto.configure(KEY_B, previous=[KEY_A])
    assert crypto.unseal(old, context="c") == "sekret"
    assert crypto.needs_rotation(old)
    new = crypto.rotate(old, context="c")
    assert not crypto.needs_rotation(new)
    crypto.configure(KEY_B)
    assert crypto.unseal(new, context="c") == "sekret"
    with pytest.raises(ValueError):
        crypto.unseal(old, context="c")


def test_plik_klucza_tworzony_raz(tmp_path):
    settings = Settings(data_dir=str(tmp_path), secret_key=None)
    first = settings.resolved_secret_key()
    assert (tmp_path / KEY_FILE).is_file()
    assert len(first) >= 32
    assert Settings(data_dir=str(tmp_path), secret_key=None).resolved_secret_key() == first


def test_klucz_z_konfiguracji_ma_pierwszenstwo(tmp_path):
    settings = Settings(data_dir=str(tmp_path), secret_key=KEY_A)
    assert settings.resolved_secret_key() == KEY_A
    assert not (tmp_path / KEY_FILE).exists()


def test_za_krotki_klucz_odrzucony():
    with pytest.raises(ValueError):
        Settings(secret_key="krotki")
