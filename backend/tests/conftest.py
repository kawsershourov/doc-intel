"""Shared fixtures: test settings, migrated test database, per-test clean session."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings

TEST_DB_URL = Settings(_env_file=None).test_database_url


def make_test_settings(tmp_path: Path, **overrides) -> Settings:
    base = dict(_env_file=None, database_url=TEST_DB_URL, llm_provider="heuristic", embedding_backend="hash",
                storage_dir=tmp_path / "storage", api_key="test-key", ocr_dpi=200)
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return make_test_settings(tmp_path)


@pytest.fixture(scope="session")
def _migrated() -> None:
    """Reset the test schema and run all migrations once per test session."""
    import asyncio

    from alembic.config import Config

    from alembic import command

    async def reset() -> None:
        eng = create_async_engine(TEST_DB_URL)
        async with eng.begin() as conn:
            await conn.execute(text("DROP SCHEMA public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))
        await eng.dispose()

    asyncio.run(reset())
    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL)
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
async def engine(_migrated) -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(TEST_DB_URL, pool_size=5)
    yield eng
    await eng.dispose()


@pytest.fixture(scope="session")
def session_factory(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def db_session(engine, session_factory) -> AsyncIterator[AsyncSession]:
    async with engine.begin() as conn:
        tables = (await conn.execute(text(
            "select string_agg(quote_ident(tablename), ', ') from pg_tables "
            "where schemaname='public' and tablename <> 'alembic_version'"))).scalar()
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    async with session_factory() as session:
        yield session
