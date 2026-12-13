"""Ustawienia aplikacji: pary klucz i wartość w bazie danych (dziś host publiczny)."""

from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class AppSetting(Base):
    """Pojedyncze ustawienie aplikacji: `key` (identyfikator) i tekstowe `value`."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(default="")
