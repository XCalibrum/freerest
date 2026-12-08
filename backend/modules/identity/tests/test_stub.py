"""Testy stubu tożsamości."""

from modules.identity import ADMIN_ID, current_user, require


async def test_current_user_zwraca_admina() -> None:
    user = await current_user()
    assert user.id == ADMIN_ID
    assert user.email == "admin@local"


async def test_require_przepuszcza() -> None:
    dep = require("object.edit")
    user = await dep(await current_user())
    assert user.id == ADMIN_ID
