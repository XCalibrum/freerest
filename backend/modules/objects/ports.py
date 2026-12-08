"""Port automatycznego udostępniania usług i kanałów dla definicji obiektu."""

from typing import Any, Protocol

from modules.objects.models import ObjectDef


class ObjectProvisioner(Protocol):
    """Tworzy, synchronizuje i usuwa usługi CRUD oraz kanały pary (obiekt, system)."""

    async def provision(
        self, session: Any, obj: ObjectDef, system_slug: str, *, dead_letter: bool = True
    ) -> None: ...

    async def unprovision(self, session: Any, obj: ObjectDef, system_slug: str) -> None: ...

    async def sync(self, session: Any, obj: ObjectDef) -> None: ...

    async def deprovision(self, session: Any, obj: ObjectDef) -> None: ...

    async def describe(self, session: Any, obj: ObjectDef, system_slug: str) -> dict[str, Any]: ...


class NullObjectProvisioner:
    """Atrapa do pracy standalone modułu `objects` bez `systems`."""

    async def provision(
        self, session: Any, obj: ObjectDef, system_slug: str, *, dead_letter: bool = True
    ) -> None:
        return None

    async def unprovision(self, session: Any, obj: ObjectDef, system_slug: str) -> None:
        return None

    async def sync(self, session: Any, obj: ObjectDef) -> None:
        return None

    async def deprovision(self, session: Any, obj: ObjectDef) -> None:
        return None

    async def describe(self, session: Any, obj: ObjectDef, system_slug: str) -> dict[str, Any]:
        return {"system": system_slug, "rest": None, "soap": None, "topic": None, "queue": None}
