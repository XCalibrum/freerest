"""Encja poświadczenia: sekret wyłącznie zaszyfrowany (AES-GCM, kontekst = id rekordu)."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Text
from sqlalchemy.orm import Mapped, mapped_column

from modules.identity import Owned


class Credential(Owned):
    __tablename__ = "credentials"

    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column()
    description: Mapped[str] = mapped_column(default="")
    folder: Mapped[str] = mapped_column(default="")
    ciphertext: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rotated_at: Mapped[datetime | None] = mapped_column(default=None)
