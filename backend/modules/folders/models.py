"""Encja foldera: grupa zasobów tego samego rodzaju z własnym kolorem."""

from typing import Any, Literal

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from modules.identity import Owned

# topiki i kolejki żyją w kontekście systemu: foldery dla systemów, obiektów i łączników
FolderKind = Literal["system", "object", "connector"]
KINDS: tuple[str, ...] = ("system", "object", "connector")
FOLDER_COLORS: tuple[str, ...] = ("blue", "green", "amber", "violet", "rose")


class FolderDef(Owned):
    """Grupa kafelków na listach: ten sam slug może istnieć w dwóch rodzajach.

    Foldery są hierarchiczne: `parent` to slug foldera-nadrzędnego tego samego
    rodzaju, pusty oznacza katalog główny."""

    __tablename__ = "folder_defs"
    __table_args__ = (UniqueConstraint("kind", "slug"),)

    kind: Mapped[str] = mapped_column(index=True)
    slug: Mapped[str] = mapped_column(index=True)
    parent: Mapped[str] = mapped_column(default="", index=True)
    name: Mapped[str] = mapped_column(default="")
    description: Mapped[str] = mapped_column(default="")
    color: Mapped[str] = mapped_column(default="blue")

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "slug": self.slug,
            "parent": self.parent,
            "name": self.name or self.slug,
            "description": self.description,
            "color": self.color,
        }
