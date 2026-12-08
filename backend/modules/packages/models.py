"""Encja paczek: ślad instalacji paczki startowej w tej bazie."""

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from modules.identity import Owned


class PackageInstall(Owned):
    """Zapis, że paczka o danym kluczu została zastosowana (stąd plomba „zainstalowana”)."""

    __tablename__ = "package_installs"

    slug: Mapped[str] = mapped_column(unique=True, index=True)
    installed_at: Mapped[datetime] = mapped_column(default=utcnow)

    def public(self) -> dict[str, Any]:
        return {"slug": self.slug, "installed_at": self.installed_at.isoformat()}
