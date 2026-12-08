"""Encje: definicja obiektu z polami i rekord z danymi."""

from datetime import datetime
from typing import Any, Literal

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from modules.identity import Owned

FieldType = Literal["text", "number", "boolean", "date", "choice", "reference"]


class ObjectDef(Owned):
    """Definicja typu obiektu: klucz, pola z typami (w tym referencja do innego obiektu).

    `systems` to slugi systemów, które ten obiekt obsługują (0..N) — przypięcie
    następuje w widoku systemu i tam generuje mocki CRUD oraz kanały tego systemu.
    """

    __tablename__ = "object_defs"

    key: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str] = mapped_column()
    description: Mapped[str] = mapped_column(default="")
    folder: Mapped[str] = mapped_column(default="")
    systems: Mapped[list[str]] = mapped_column(JSON, default=list)
    # lista pól: {key, label, type, required, unique, masked, searchable, options?, reference?, hidden}
    fields_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    retired_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    # pole, po którym mocki CRUD szukają rekordu w `/{obiekt}/{id}`; puste = wewnętrzne id rekordu
    id_field: Mapped[str] = mapped_column(default="")
    # relacje dokładane do rekordu w komunikatach tematów i kolejek par (`client`, `items.product`)
    publish_expand: Mapped[list[str] | None] = mapped_column(JSON, default=list)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "folder": self.folder,
            "systems": self.systems,
            "fields": [f for f in self.fields_json if not f.get("hidden")],
            "retired_keys": self.retired_keys,
            "id_field": self.id_field,
            "publish_expand": list(self.publish_expand or []),
        }


class ObjectRecord(Owned):
    """Pojedynczy zapis obiektu (stan mocka)."""

    __tablename__ = "object_records"

    object_id: Mapped[str] = mapped_column(index=True)
    data_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "object": self.object_id, "data": self.data_json}
