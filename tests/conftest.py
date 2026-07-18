from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from partner_sync import legacy_erp
from partner_sync.database import get_session
from partner_sync.main import app
from partner_sync.models import Base


@pytest_asyncio.fixture
async def session_factory(tmp_path, monkeypatch):
    """A fresh SQLite DB per test, wired into the app via dependency override,
    plus a fresh legacy ERP file so the two never bleed across tests."""
    db_path = tmp_path / "test_platform.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    monkeypatch.setattr(legacy_erp.settings, "legacy_db_path", str(tmp_path / "test_legacy.db"))

    async def override_get_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    yield factory
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session_factory):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def db_session(session_factory):
    """A raw session for tests that set up data directly, bypassing the API."""
    async with session_factory() as session:
        yield session


async def register_and_login(client: AsyncClient, email: str, password: str = "TestPass123!", company: str = "Test Co") -> dict:
    resp = await client.post(
        "/auth/register", json={"email": email, "password": password, "company_name": company}
    )
    assert resp.status_code == 201, resp.text
    resp = await client.post("/auth/token", data={"username": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
