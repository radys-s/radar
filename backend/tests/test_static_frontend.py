from __future__ import annotations

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app


def app_with_dist(tmp_path, dist):
    return create_app(
        settings=Settings(
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'db.sqlite').as_posix()}",
            probe_enabled=False,
            network_detection_enabled=False,
            probe_discovery_enabled=False,
            frontend_dist_dir=dist,
        )
    )


async def get(app, path):
    transport = ASGITransport(app=app, client=("127.0.0.1", 45000))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


async def test_built_ui_is_served_next_to_the_api(tmp_path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>Radar UI</title>", encoding="utf-8")
    app = app_with_dist(tmp_path, dist)
    try:
        page = await get(app, "/")
        health = await get(app, "/api/v1/health")
    finally:
        await app.state.database_engine.dispose()

    assert "Radar UI" in page.text
    # The static mount must not shadow the API.
    assert health.json()["status"] == "ok"


async def test_without_a_build_the_api_alone_answers(tmp_path) -> None:
    app = app_with_dist(tmp_path, tmp_path / "missing")
    try:
        root = await get(app, "/")
        health = await get(app, "/api/v1/health")
    finally:
        await app.state.database_engine.dispose()

    assert root.status_code == 404
    assert health.status_code == 200
