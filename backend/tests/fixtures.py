"""Wspólne fixturei testów backendu: baza w pamięci i klient HTTP."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.core import crypto, listeners
from app.core import db as dbmod
from app.core.db import EngineHolder
from app.main import create_app

TEST_SECRET_KEY = "freerest-test-key-0123456789abcdef-0123456789"


@pytest.fixture(autouse=True)
def _crypto_key():
    """Testy szyfrują stałym kluczem, bez pliku ``var/secret.key``."""
    crypto.configure(TEST_SECRET_KEY)
    listeners.set_inline(True)  # wspólne połączenie SQLite: słuchacze publikacji po kolei
    yield
    crypto.configure(TEST_SECRET_KEY)
    listeners.set_inline(False)


@pytest.fixture
async def client(monkeypatch: pytest.MonkeyPatch):
    """Klient HTTP aplikacji na bazie w pamięci (testy nie dotykają pliku var/)."""
    test_holder = EngineHolder("sqlite+aiosqlite:///:memory:")
    monkeypatch.setattr(dbmod, "holder", test_holder)
    await test_holder.init_db()
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await test_holder.engine.dispose()
