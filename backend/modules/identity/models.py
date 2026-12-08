"""Encje identity: użytkownik i baza encje-własność."""

from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped, new_id


class User(Base, Timestamped):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(default="admin")


class Owned(Base, Timestamped):
    """Baza encji biznesowych: właściciel z `current_user`, bez FK (logowanie włączone później)."""

    __abstract__ = True

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(index=True)
