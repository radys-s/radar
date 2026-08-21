from __future__ import annotations

import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect, status

from app.api.dependencies import (
    AdminCsrfDependency,
    SessionDependency,
    UserDependency,
    validate_snapshot_origin,
)
from app.core.time import utc_now
from app.schemas.calibrations import CalibrationSessionCreate, CalibrationSessionRead
from app.schemas.devices import DeviceHistory, DeviceRead
from app.schemas.locations import LocationEstimate
from app.schemas.snapshots import SnapshotCreate, SnapshotCreated
from app.schemas.system import CapabilitiesResponse, HealthResponse
from app.schemas.zones import ZoneCreate, ZoneRead
from app.services.calibrations import CalibrationService
from app.services.devices import DeviceService
from app.services.locations import LocationService
from app.services.snapshots import SnapshotService
from app.services.zones import ZoneService
from app.services.auth import AuthService

router = APIRouter(prefix="/api/v1")


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(timestamp=utc_now())


@router.get("/capabilities", response_model=CapabilitiesResponse)
async def capabilities() -> CapabilitiesResponse:
    return CapabilitiesResponse(
        observed_fields=[
            "mac",
            "ip",
            "reported_name",
            "band",
            "rx_rate_mbps",
            "tx_rate_mbps",
            "connected_seconds",
            "active",
        ],
        localization_features=[
            "band",
            "rx_rate_mbps",
            "tx_rate_mbps",
        ],
        excluded_localization_fields=[
            "ip",
            "mac",
            "reported_name",
            "connected_seconds",
            "traffic_volume",
        ],
    )


@router.post(
    "/snapshots",
    response_model=SnapshotCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_snapshot(
    payload: SnapshotCreate,
    session: SessionDependency,
    request: Request,
) -> SnapshotCreated:
    validate_snapshot_origin(request)
    return await SnapshotService(session, request.app.state.events).ingest(payload)


@router.get("/devices", response_model=list[DeviceRead])
async def list_devices(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
) -> list[DeviceRead]:
    return await DeviceService(
        session,
        stale_after_seconds=request.app.state.settings.stale_after_seconds,
    ).list_devices()


@router.get("/devices/{device_id}/history", response_model=DeviceHistory)
async def device_history(
    device_id: UUID,
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
) -> DeviceHistory:
    return await DeviceService(
        session,
        stale_after_seconds=request.app.state.settings.stale_after_seconds,
    ).history(str(device_id), limit)


@router.get("/zones", response_model=list[ZoneRead])
async def list_zones(
    session: SessionDependency,
    _user: UserDependency,
) -> list[ZoneRead]:
    return await ZoneService(session).list_zones()


@router.post("/zones", response_model=ZoneRead, status_code=status.HTTP_201_CREATED)
async def create_zone(
    payload: ZoneCreate,
    session: SessionDependency,
    _admin: AdminCsrfDependency,
) -> ZoneRead:
    return await ZoneService(session).create(payload)


@router.post(
    "/calibrations/sessions",
    response_model=CalibrationSessionRead,
    status_code=status.HTTP_201_CREATED,
)
async def start_calibration(
    payload: CalibrationSessionCreate,
    session: SessionDependency,
    request: Request,
    _admin: AdminCsrfDependency,
) -> CalibrationSessionRead:
    return await CalibrationService(session, request.app.state.events).start(payload)


@router.get("/calibrations/sessions", response_model=list[CalibrationSessionRead])
async def list_calibrations(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    device_id: UUID | None = None,
) -> list[CalibrationSessionRead]:
    return await CalibrationService(session, request.app.state.events).list_sessions(
        str(device_id) if device_id else None
    )


@router.post(
    "/calibrations/sessions/{calibration_session_id}/stop",
    response_model=CalibrationSessionRead,
)
async def stop_calibration(
    calibration_session_id: UUID,
    session: SessionDependency,
    request: Request,
    _admin: AdminCsrfDependency,
) -> CalibrationSessionRead:
    return await CalibrationService(session, request.app.state.events).stop(
        str(calibration_session_id)
    )


def location_service(session: AsyncSession, request: Request) -> LocationService:
    settings = request.app.state.settings
    return LocationService(
        session,
        request.app.state.localization_engine,
        stale_after_seconds=settings.stale_after_seconds,
        window_seconds=settings.localization_window_seconds,
    )


@router.get("/locations", response_model=list[LocationEstimate])
async def list_locations(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
) -> list[LocationEstimate]:
    return await location_service(session, request).list_estimates()


@router.get("/locations/{device_id}", response_model=LocationEstimate)
async def current_location(
    device_id: UUID,
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
) -> LocationEstimate:
    return await location_service(session, request).get_estimate(str(device_id))


@router.websocket("/events")
async def events(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    allowed_origins = websocket.app.state.settings.cors_origins
    if origin is not None and origin not in allowed_origins:
        await websocket.close(code=1008, reason="origin not allowed")
        return
    session_token = websocket.cookies.get(websocket.app.state.settings.auth_cookie_name)
    async with websocket.app.state.session_factory() as session:
        context = await AuthService(
            session,
            websocket.app.state.settings,
        ).resolve_session(session_token)
        await session.commit()
    if context is None:
        await websocket.close(code=1008, reason="authentication required")
        return
    await websocket.accept()
    broker = websocket.app.state.events
    queue = broker.subscribe()
    try:
        while True:
            event = await queue.get()
            await websocket.send_json(event)
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        broker.unsubscribe(queue)
