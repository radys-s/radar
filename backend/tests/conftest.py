from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.base import Base
from app.db.models import Network
from app.main import create_app


async def build_test_app(tmp_path, **overrides):
    """Create an app on a throwaway database.

    ``overrides`` are passed to Settings; tests that need a non-default setting
    (for example the cookie flags) can pass it explicitly.
    """
    database_path = (tmp_path / "test.db").as_posix()
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{database_path}",
        stale_after_seconds=3600,
        localization_window_seconds=120,
        probe_enabled=False,
        network_detection_enabled=False,
        probe_discovery_enabled=False,
        frontend_dist_dir=tmp_path / "no-dist",
        **overrides,
    )
    app = create_app(settings=settings)
    async with app.state.database_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    # Every request is scoped to the network the computer is on, so tests run on
    # one that is already confirmed - the untrusted paths have their own tests.
    async with app.state.session_factory() as session:
        network = Network(
            gateway_mac="aa:bb:cc:00:00:01",
            gateway_ip="192.168.1.1",
            name="Test network",
            trusted=True,
        )
        session.add(network)
        await session.commit()
    app.state.active_network.network_id = network.id
    app.state.active_network.trusted = True
    app.state.test_network_id = network.id
    return app


@pytest_asyncio.fixture
async def test_app(tmp_path):
    # The ASGI test client talks plain http, and httpx refuses to send a Secure
    # cookie back over http, so the shared fixtures opt out explicitly. The
    # secure default itself is asserted in test_auth.py.
    app = await build_test_app(tmp_path, auth_cookie_secure=False)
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
