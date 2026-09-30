from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.adapters.localization_core import LinkFingerprintLocalizationAdapter
from app.api.auth_routes import router as auth_router
from app.api.routes import router
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.core.rate_limit import InMemoryRateLimiter
from app.db.session import create_database_engine, create_session_factory
from app.events import EventBroker
from app.ports.localization import LocalizationEnginePort
from app.probe.agent import ProbeAgent
from app.probe.state import ActiveNetwork
from app.schemas.common import SCHEMA_VERSION

DEFAULT_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(
    settings: Settings | None = None,
    localization_engine: LocalizationEnginePort | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    database_engine = create_database_engine(resolved_settings.database_url)

    @asynccontextmanager
    async def lifespan(instance: FastAPI):
        probe: ProbeAgent = instance.state.probe_agent
        probe.start()
        try:
            yield
        finally:
            await probe.stop()
            await database_engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.database_engine = database_engine
    app.state.session_factory = create_session_factory(database_engine)
    app.state.events = EventBroker()
    app.state.rate_limiter = InMemoryRateLimiter()
    app.state.bootstrap_lock = asyncio.Lock()
    app.state.active_network = ActiveNetwork()
    app.state.probe_agent = ProbeAgent(
        app.state.session_factory,
        app.state.events,
        resolved_settings,
        state=app.state.active_network,
    )
    app.state.localization_engine = localization_engine or LinkFingerprintLocalizationAdapter(
        stale_after_seconds=resolved_settings.stale_after_seconds,
        window_seconds=resolved_settings.localization_window_seconds,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_origin_regex=resolved_settings.chrome_extension_origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    @app.exception_handler(ApplicationError)
    async def application_error_handler(_: Request, exc: ApplicationError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Session"} if exc.status_code == 401 else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"schema_version": SCHEMA_VERSION, "detail": str(exc)},
            headers=headers,
        )

    app.include_router(auth_router)
    app.include_router(router)
    # Mounted last so every API route wins; without a build the dev server serves the UI.
    dist = resolved_settings.frontend_dist_dir or DEFAULT_FRONTEND_DIST
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
