"""Porty paczek: łączniki (R20) w paczce. Realizację podpina `app/wiring.py` (bez zależności packages → connectors)."""

from typing import Any, Protocol


class ConnectorPackager(Protocol):
    async def apply(
        self, session: Any, owner_id: str, items: list[dict[str, Any]]
    ) -> list[str]: ...

    async def export(self, session: Any, refs: list[str] | None = None) -> list[dict[str, Any]]: ...


class NullConnectorPackager:
    """Bez modułu łączników: klucz `connectors` w paczce jest pomijany."""

    async def apply(self, session: Any, owner_id: str, items: list[dict[str, Any]]) -> list[str]:
        return ["Łączniki w paczce pominięte: moduł łączników nie jest podpięty."] if items else []

    async def export(self, session: Any, refs: list[str] | None = None) -> list[dict[str, Any]]:
        return []


connector_packager: ConnectorPackager = NullConnectorPackager()


def set_connector_packager(packager: ConnectorPackager) -> None:
    global connector_packager
    connector_packager = packager
