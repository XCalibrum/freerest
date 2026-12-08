"""Zależności FastAPI warstwy API: current_user i require(uprawnienie).

Na start bez logowania: wszystkim rządzi stub „admin”. Włączenie auth zmieni tylko to
miejsce, endpointy już dziś przez nie przechodzą.
"""

from fastapi import Depends

from modules.identity.models import User

ADMIN_ID = "u-admin"


async def current_user() -> User:
    return User(id=ADMIN_ID, email="admin@local", name="admin")


def require(permission: str):
    """Fabryka zależności pod uprawnienie `<zasób>.<akcja>`. Stub zawsze przepuszcza."""

    async def _dep(user: User = Depends(current_user)) -> User:
        return user

    _dep.permission = permission  # type: ignore[attr-defined]
    return _dep
