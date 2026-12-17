"""Migracje przy starcie: stara baza z folderami topików/kolejek uruchamia się i działa."""

from pathlib import Path

from sqlalchemy import inspect, text

from app.core.db import EngineHolder


async def test_stara_baza_bez_folderow_kanalow(tmp_path: Path) -> None:
    holder = EngineHolder(f"sqlite+aiosqlite:///{tmp_path / 'old.db'}")
    async with holder.engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE topic_defs (id VARCHAR PRIMARY KEY, owner_id VARCHAR NOT NULL,"
                " created_at DATETIME NOT NULL, slug VARCHAR NOT NULL, name VARCHAR NOT NULL,"
                " folder VARCHAR NOT NULL, system VARCHAR NOT NULL,"
                " managed_object VARCHAR NOT NULL)"
            )
        )
        await conn.execute(
            text(
                "CREATE TABLE folder_defs (id VARCHAR PRIMARY KEY, owner_id VARCHAR NOT NULL,"
                " created_at DATETIME NOT NULL, kind VARCHAR NOT NULL, slug VARCHAR NOT NULL,"
                " parent VARCHAR NOT NULL, name VARCHAR NOT NULL, description VARCHAR NOT NULL,"
                " color VARCHAR NOT NULL)"
            )
        )
        for kind in ("system", "topic", "queue"):
            await conn.execute(
                text(
                    "INSERT INTO folder_defs VALUES (:id, 'u', '2026-01-01', :k, 'f', '', 'F', '', 'blue')"
                ),
                {"id": kind, "k": kind},
            )
    import app.models  # noqa: F401 — pełny schemat

    await holder.init_db()
    await holder.init_db()  # idempotentnie
    async with holder.engine.begin() as conn:
        cols = [r[1] for r in await conn.execute(text("PRAGMA table_info(topic_defs)"))]
        kinds = [r[0] for r in await conn.execute(text("SELECT kind FROM folder_defs"))]
        await conn.execute(
            text(
                "INSERT INTO topic_defs (id, owner_id, created_at, slug, name, system, managed_object)"
                " VALUES ('t', 'u', '2026-01-01', 'x', '', '', '')"
            )
        )
    assert "folder" not in cols
    assert kinds == ["system"]
    await holder.engine.dispose()


async def test_stary_lacznik_v1_znika_przy_starcie(tmp_path: Path) -> None:
    holder = EngineHolder(f"sqlite+aiosqlite:///{tmp_path / 'v1.db'}")
    async with holder.engine.begin() as conn:
        await conn.execute(
            text("CREATE TABLE connector_defs (id VARCHAR PRIMARY KEY, exposure JSON NOT NULL)")
        )
        await conn.execute(text("INSERT INTO connector_defs VALUES ('c1', '{}')"))
    import app.models  # noqa: F401 — pełny schemat

    await holder.init_db()
    await holder.init_db()  # idempotentnie
    async with holder.engine.begin() as conn:
        tables = await conn.run_sync(lambda c: inspect(c).get_table_names())
    assert "connector_defs" not in tables and "connectors" in tables
    await holder.engine.dispose()


async def test_stara_baza_dostaje_mcp_enabled_wylaczone(tmp_path: Path) -> None:
    holder = EngineHolder(f"sqlite+aiosqlite:///{tmp_path / 'mcp.db'}")
    async with holder.engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE system_defs (id VARCHAR PRIMARY KEY, owner_id VARCHAR NOT NULL,"
                " created_at DATETIME NOT NULL, slug VARCHAR NOT NULL, name VARCHAR NOT NULL,"
                " description VARCHAR NOT NULL, folder VARCHAR NOT NULL)"
            )
        )
        await conn.execute(
            text("INSERT INTO system_defs VALUES ('s', 'u', '2026-01-01', 'x', 'X', '', '')")
        )
    import app.models  # noqa: F401

    await holder.init_db()
    async with holder.engine.begin() as conn:
        values = [r[0] for r in await conn.execute(text("SELECT mcp_enabled FROM system_defs"))]
    assert values == [0]
    await holder.engine.dispose()


async def test_plik_sqlite_czeka_na_blokade_zapisu(tmp_path: Path) -> None:
    """Równoległy zapis czeka na blokadę (busy_timeout), zamiast kończyć się „database is locked” po 5 s."""
    holder = EngineHolder(f"sqlite+aiosqlite:///{tmp_path / 'busy.db'}")
    async with holder.engine.connect() as conn:
        busy = (await conn.execute(text("PRAGMA busy_timeout"))).scalar_one()
    await holder.engine.dispose()
    assert busy == 30_000
