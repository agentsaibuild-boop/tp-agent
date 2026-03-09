"""
Test infrastructure.

Requirements:
  - PostgreSQL running with a `tp_test` database (same credentials as dev).
  - pgvector extension installed in tp_test.

Run from apps/api/:
  pip install -r requirements.txt -r requirements-dev.txt
  pytest
"""
from __future__ import annotations
import os
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import text

# Import all models so metadata is fully populated before create_all
import app.models  # noqa: F401

from app.database import Base, get_db
from app.main import app

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://tp_user:tp_pass@localhost:5432/tp_test",
)

_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
_TestSession = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
async def setup_test_db():
    """Create all tables once per test session; drop them at the end."""
    async with _engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await _engine.dispose()


@pytest.fixture(autouse=True)
async def clean_tables():
    """Truncate all tables between tests so each test starts fresh."""
    yield
    async with _engine.begin() as conn:
        # Truncate in reverse-dependency order
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


@pytest.fixture
async def db_session():
    async with _TestSession() as session:
        yield session


@pytest.fixture
async def client(db_session):
    """AsyncClient wired to the FastAPI app with the test DB session.

    The startup event calls init_db() which would try to connect to the real
    DB (its engine is created at module-import time from settings). We mock it
    out so tests run without a live tp_db connection.
    """
    from unittest.mock import patch, AsyncMock

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with patch("app.main.init_db", new=AsyncMock()):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def register_user(
    client: AsyncClient,
    email: str = "test@example.com",
    password: str = "password123",
    display_name: str = "Test User",
) -> dict:
    """Register a user and return the TokenResponse dict."""
    resp = await client.post("/auth/register", json={
        "email": email,
        "password": password,
        "display_name": display_name,
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


async def auth_headers(
    client: AsyncClient,
    email: str = "test@example.com",
    password: str = "password123",
    display_name: str = "Test User",
) -> dict:
    """Register (or use existing) user and return Authorization headers."""
    data = await register_user(client, email, password, display_name)
    return {"Authorization": f"Bearer {data['access_token']}"}
