"""Baza danych: silnik async, sesja FastAPI, baza deklaratywna."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import JSON, Boolean, Column, Integer, inspect
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(UTC)


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


def new_id() -> str:
    return uuid4().hex


def _ensure_sqlite_dir(url: str) -> None:
    """Tworzy katalog pliku bazy SQLite, żeby start bez przygotowanego katalogu nie padał."""
    prefix = "sqlite+aiosqlite:///"
    if not url.startswith(prefix):
        return
    path = url.removeprefix(prefix)
    if not path or path == ":memory:":
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)


SQLITE_BUSY_TIMEOUT_S = 30


class EngineHolder:
    """Silnik i fabryka sesji, zastępowane w testach przez instancję z bazą w pamięci."""

    def __init__(self, url: str) -> None:
        kwargs: dict = {}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        else:
            _ensure_sqlite_dir(url)
            if url.startswith("sqlite"):
                # zapis czeka na blokadę innej transakcji zamiast od razu kończyć się
                # „database is locked” (domyślnie sqlite3 czeka tylko 5 s)
                kwargs["connect_args"] = {"timeout": SQLITE_BUSY_TIMEOUT_S}
        self.engine: AsyncEngine = create_async_engine(url, **kwargs)
        self.sessionmaker: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine, expire_on_commit=False
        )

    async def init_db(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(add_missing_columns)
            await conn.run_sync(drop_obsolete)


def _literal_for(column: Column) -> str:
    """Wartość domyślna dla ALTER TABLE na istniejących wierszach."""
    type_ = column.type
    if isinstance(type_, JSON):
        return "'null'"
    if isinstance(type_, Boolean):
        return "0"
    if isinstance(type_, Integer):
        return "0"
    return "''"


def add_missing_columns(conn: Connection) -> None:
    """`create_all` nie zmienia istniejących tabel, więc tu dodajemy brakujące kolumny.

    Funkcja jest idempotentna: kolumna obecna w bazie jest pomijana, więc można
    ją wykonywać przy każdym starcie.
    """
    inspector = inspect(conn)
    for name, table in Base.metadata.tables.items():
        if not inspector.has_table(name):
            continue
        existing = {c["name"] for c in inspector.get_columns(name)}
        for column in table.columns:
            if column.name in existing:
                continue
            sql_type = column.type.compile(conn.dialect)
            stmt = f"ALTER TABLE {name} ADD COLUMN {column.name} {sql_type}"
            if not column.nullable:
                stmt += f" NOT NULL DEFAULT {_literal_for(column)}"
            conn.exec_driver_sql(stmt)


# kolumny usunięte z modeli: NOT NULL bez domyślnej wartości po stronie bazy blokowałyby INSERT
OBSOLETE_COLUMNS: dict[str, tuple[str, ...]] = {
    "topic_defs": ("folder",),  # foldery tylko dla systemów i obiektów (topiki żyją w systemie)
    "queue_defs": ("folder",),
}
OBSOLETE_ROWS: tuple[str, ...] = ("DELETE FROM folder_defs WHERE kind IN ('topic', 'queue')",)
# tabele modeli, których już nie ma: łącznik v1 (jedna operacja) zastąpiony parą systemów (`connectors`)
OBSOLETE_TABLES: tuple[str, ...] = ("connector_defs",)


def drop_obsolete(conn: Connection) -> None:
    """Idempotentne sprzątanie po zmianach schematu: kolumny i wiersze, których model już nie zna."""
    inspector = inspect(conn)
    for table, columns in OBSOLETE_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {c["name"] for c in inspector.get_columns(table)}
        for column in columns:
            if column in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN {column}")
    if inspector.has_table("folder_defs"):
        for stmt in OBSOLETE_ROWS:
            conn.exec_driver_sql(stmt)
    for table in OBSOLETE_TABLES:
        if inspector.has_table(table):
            conn.exec_driver_sql(f"DROP TABLE {table}")
            # przebiegi usuniętych łączników nie mają już właściciela
            if table == "connector_defs" and inspector.has_table("connector_runs"):
                conn.exec_driver_sql("DELETE FROM connector_runs")


def create_db() -> EngineHolder:
    return EngineHolder(get_settings().db_url)


holder: EngineHolder = create_db()


async def get_session() -> AsyncIterator[AsyncSession]:
    async with holder.sessionmaker() as session:
        yield session
