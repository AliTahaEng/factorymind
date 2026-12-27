"""The migrations end at the schema of the models, and say what they do to rows in the way."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

SERVICE = Path(__file__).resolve().parents[2]
DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="migrations need Postgres: set TEST_DATABASE_URL")


def alembic(*args: str) -> str:
    """Run it as the container does, on a process of its own: it brings its own event loop."""
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=SERVICE, env={**os.environ, "DATABASE_URL": DATABASE_URL}, capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stderr
    return done.stderr


@pytest.fixture
async def database():
    """An empty database, before and after."""
    engine = create_async_engine(DATABASE_URL)
    empty = [text("DROP SCHEMA public CASCADE"), text("CREATE SCHEMA public")]
    async with engine.begin() as connection:
        for statement in empty:
            await connection.execute(statement)
    yield engine
    async with engine.begin() as connection:
        for statement in empty:
            await connection.execute(statement)
    await engine.dispose()


@pytest.mark.asyncio
async def test_the_migrations_end_at_the_schema_of_the_models(database):
    alembic("upgrade", "head")
    alembic("check")
    alembic("downgrade", "base")
    alembic("upgrade", "head")
    alembic("check")


@pytest.mark.asyncio
async def test_of_two_users_with_one_email_the_older_keeps_it(database):
    alembic("upgrade", "003")
    async with database.begin() as connection:
        await connection.execute(text(
            "INSERT INTO users (id, username, email, hashed_password, created_at) VALUES"
            " (gen_random_uuid(), 'later', 'shared@example.com', 'x', '2026-02-01'),"
            " (gen_random_uuid(), 'first', 'shared@example.com', 'x', '2026-01-01'),"
            " (gen_random_uuid(), 'nobody', NULL, 'x', NULL)"
        ))
    log = alembic("upgrade", "head")
    async with database.connect() as connection:
        emails = dict((await connection.execute(text("SELECT username, email FROM users"))).all())
    assert emails == {
        "admin": "admin@factorymind.local", "operator": "operator@factorymind.local",
        "first": "shared@example.com", "later": None, "nobody": None,
    }
    assert "later" in log
