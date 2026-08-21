from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.base import Base
from app.main import create_app


@pytest_asyncio.fixture
async def test_app(tmp_path):
    database_path = (tmp_path / "test.db").as_posix()
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{database_path}",
        stale_after_seconds=3600,
        localization_window_seconds=120,
        probe_enabled=False,
        probe_discovery_enabled=False,
    )
    app = create_app(settings=settings)
    async with app.state.database_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield app

    await app.state.database_engine.dispose()


@pytest_asyncio.fixture
async def anonymous_api_client(test_app):
    transport = ASGITransport(app=test_app, client=("127.0.0.1", 45000))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def api_client(test_app):
    transport = ASGITransport(app=test_app, client=("127.0.0.1", 45001))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        bootstrap = await client.post(
            "/api/v1/auth/bootstrap",
            json={
                "username": "admin",
                "display_name": "Test Admin",
                "password": "test-admin-password",
            },
        )
        if bootstrap.status_code == 409:
            bootstrap = await client.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": "test-admin-password"},
            )
        assert bootstrap.status_code in (200, 201), bootstrap.text
        client.headers["X-CSRF-Token"] = bootstrap.json()["csrf_token"]
        yield client
