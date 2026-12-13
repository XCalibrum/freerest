"""Katalog danych w tmp i czyste stany procesowe: testy nie dotykają `var/`."""

import pytest

from app.core.config import get_settings
from modules.agent import grants, live, router


@pytest.fixture(autouse=True)
def agent_dir(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "data_dir", str(tmp_path))
    router._status_cache.clear()
    live.ACTIVE.clear()
    grants._grants.clear()
    return tmp_path / "agent"
