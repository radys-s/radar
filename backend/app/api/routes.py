from __future__ import annotations

import asyncio
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, WebSocket, WebSocketDisconnect, status

from app.api.dependencies import (
    AdminCsrfDependency,
    AdminDependency,
    NetworkIdDependency,
    RequiredNetworkDependency,
    SessionDependency,
    UserDependency,
    validate_snapshot_origin,
)
from app.core.errors import AuthorizationError
from app.core.time import utc_now
from app.schemas.accuracy import AccuracyReport
from app.schemas.calibrations import CalibrationSessionCreate, CalibrationSessionRead
from app.schemas.devices import DeviceHistory, DeviceMerge, DeviceRead
from app.schemas.locations import LocationEstimate
from app.schemas.networks import ActiveNetworkRead, NetworkRead, NetworkRename, NetworkTrust
from app.schemas.probe_nodes import ProbeNodeCreate, ProbeNodeCreated, ProbeNodeRead, ProbeTargets
from app.schemas.snapshots import SnapshotCreate, SnapshotCreated
from app.schemas.system import CapabilitiesResponse, HealthResponse
from app.schemas.zones import ZoneCreate, ZoneRead
from app.services.accuracy import AccuracyService
from app.services.calibrations import CalibrationService
from app.services.devices import DeviceService
from app.services.locations import LocationService
from app.services.networks import NetworkService
from app.services.probe_nodes import ProbeNodeService
from app.services.snapshots import SnapshotService
from app.services.zones import ZoneService
from app.services.auth import AuthService

router = APIRouter(prefix="/api/v1")

# A node pings every few seconds; this only stops a runaway or hostile client.
PROBE_BATCHES_PER_MINUTE = 120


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
            "rtt_ms",
            "rtt_jitter_ms",
            "loss_ratio",
        ],
        # The first three come from Radar's own probe on any network; band and
        # link rates need the optional router extension.
        localization_features=[
            "rtt_ms",
            "rtt_jitter_ms",
            "loss_ratio",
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
    network_id: RequiredNetworkDependency,
) -> SnapshotCreated:
    validate_snapshot_origin(request)
    if payload.source.kind == "remote_probe":
        payload = await _authenticate_remote_probe(payload, request, session, network_id)
    return await SnapshotService(session, request.app.state.events).ingest(payload, network_id)


async def _authenticate_remote_probe(
    payload: SnapshotCreate, request: Request, session, network_id: str
) -> SnapshotCreate:
    """Check the node's key and make the batch trustworthy.

    A node's clock is not trusted, so the batch is stamped with server time. It
    may report only what it measures itself - latency, jitter, loss - never the
    router-side fields only the router extension can see.
    """
    node = await ProbeNodeService(session).authenticate(
        request.headers.get("x-probe-key"), network_id
    )
    if payload.source.source_key != node.source_key:
        raise AuthorizationError("source_key does not belong to this probe key")
    await request.app.state.rate_limiter.check(
        f"probe:{node.id}", limit=PROBE_BATCHES_PER_MINUTE, window_seconds=60
    )
    now = utc_now()
    clients = [
        client.model_copy(
            update={
                "band": None,
                "link_rate_mbps": None,
                "rx_rate_mbps": None,
                "tx_rate_mbps": None,
                "connected_seconds": None,
                "active": None,
            }
        )
        for client in payload.clients
    ]
    return payload.model_copy(update={"captured_at": now, "clients": clients})


@router.post(
    "/probe-nodes",
    response_model=ProbeNodeCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_probe_node(
    payload: ProbeNodeCreate,
    session: SessionDependency,
    _admin: AdminCsrfDependency,
    network_id: RequiredNetworkDependency,
) -> ProbeNodeCreated:
    return await ProbeNodeService(session).create(payload.name, network_id)


@router.get("/probe-nodes", response_model=list[ProbeNodeRead])
async def list_probe_nodes(
    session: SessionDependency,
    _admin: AdminDependency,
) -> list[ProbeNodeRead]:
    return await ProbeNodeService(session).list_nodes()


@router.get("/probe-nodes/targets", response_model=ProbeTargets)
async def probe_targets(
    session: SessionDependency,
    request: Request,
    network_id: RequiredNetworkDependency,
) -> ProbeTargets:
    service = ProbeNodeService(session)
    await service.authenticate(request.headers.get("x-probe-key"), network_id)
    return await service.targets(network_id)


@router.get("/devices", response_model=list[DeviceRead])
async def list_devices(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    network_id: NetworkIdDependency,
) -> list[DeviceRead]:
    if network_id is None:
        return []
    return await DeviceService(
        session,
        network_id,
        stale_after_seconds=request.app.state.settings.stale_after_seconds,
    ).list_devices()


@router.get("/devices/{device_id}/history", response_model=DeviceHistory)
async def device_history(
    device_id: UUID,
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    network_id: RequiredNetworkDependency,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
) -> DeviceHistory:
    return await DeviceService(
        session,
        network_id,
        stale_after_seconds=request.app.state.settings.stale_after_seconds,
    ).history(str(device_id), limit)


@router.post("/devices/{device_id}/merge", response_model=DeviceRead)
async def merge_device(
    device_id: UUID,
    payload: DeviceMerge,
    session: SessionDependency,
    request: Request,
    network_id: RequiredNetworkDependency,
    _admin: AdminCsrfDependency,
) -> DeviceRead:
    result = await DeviceService(
        session,
        network_id,
        stale_after_seconds=request.app.state.settings.stale_after_seconds,
    ).merge(str(device_id), str(payload.target_id))
    request.app.state.events.publish("device.merged", {"device_id": str(payload.target_id)})
    return result


@router.get("/zones", response_model=list[ZoneRead])
async def list_zones(
    session: SessionDependency,
    _user: UserDependency,
    network_id: NetworkIdDependency,
) -> list[ZoneRead]:
    if network_id is None:
        return []
    return await ZoneService(session, network_id).list_zones()


@router.post("/zones", response_model=ZoneRead, status_code=status.HTTP_201_CREATED)
async def create_zone(
    payload: ZoneCreate,
    session: SessionDependency,
    _admin: AdminCsrfDependency,
    network_id: RequiredNetworkDependency,
) -> ZoneRead:
    return await ZoneService(session, network_id).create(payload)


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
    network_id: RequiredNetworkDependency,
) -> CalibrationSessionRead:
    return await CalibrationService(session, request.app.state.events, network_id).start(payload)


@router.post(
    "/calibrations/confirm",
    response_model=CalibrationSessionRead,
    status_code=status.HTTP_201_CREATED,
)
async def confirm_calibration(
    payload: CalibrationSessionCreate,
    session: SessionDependency,
    request: Request,
    _admin: AdminCsrfDependency,
    network_id: RequiredNetworkDependency,
) -> CalibrationSessionRead:
    return await CalibrationService(session, request.app.state.events, network_id).confirm(payload)


@router.get("/calibrations/sessions", response_model=list[CalibrationSessionRead])
async def list_calibrations(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    network_id: NetworkIdDependency,
    device_id: UUID | None = None,
) -> list[CalibrationSessionRead]:
    if network_id is None:
        return []
    return await CalibrationService(session, request.app.state.events, network_id).list_sessions(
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
    network_id: RequiredNetworkDependency,
) -> CalibrationSessionRead:
    return await CalibrationService(session, request.app.state.events, network_id).stop(
        str(calibration_session_id)
    )


def location_service(
    session: AsyncSession, request: Request, network_id: str
) -> LocationService:
    settings = request.app.state.settings
    return LocationService(
        session,
        request.app.state.localization_engine,
        network_id,
        stale_after_seconds=settings.stale_after_seconds,
        window_seconds=settings.localization_window_seconds,
    )


@router.get("/locations", response_model=list[LocationEstimate])
async def list_locations(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    network_id: NetworkIdDependency,
) -> list[LocationEstimate]:
    if network_id is None:
        return []
    return await location_service(session, request, network_id).list_estimates()


@router.get("/locations/{device_id}", response_model=LocationEstimate)
async def current_location(
    device_id: UUID,
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    network_id: RequiredNetworkDependency,
) -> LocationEstimate:
    return await location_service(session, request, network_id).get_estimate(str(device_id))


@router.get("/accuracy", response_model=AccuracyReport)
async def accuracy(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
    network_id: NetworkIdDependency,
    probe_nodes: Annotated[Literal["on", "off"], Query()] = "on",
) -> AccuracyReport:
    """`probe_nodes=off` evaluates as if no second node existed - the baseline to compare against."""
    if network_id is None:
        return AccuracyReport(devices=[])
    return await AccuracyService(
        session, request.app.state.localization_engine, network_id
    ).report(include_probe_nodes=probe_nodes == "on")


@router.get("/networks", response_model=list[NetworkRead])
async def list_networks(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
) -> list[NetworkRead]:
    return await NetworkService(session, request.app.state.events).list_networks()


@router.get("/networks/active", response_model=ActiveNetworkRead)
async def active_network(
    session: SessionDependency,
    request: Request,
    _user: UserDependency,
) -> ActiveNetworkRead:
    return await NetworkService(session, request.app.state.events).active(
        request.app.state.active_network.network_id
    )


@router.post("/networks/{network_id}/trust", response_model=NetworkRead)
async def trust_network(
    network_id: UUID,
    payload: NetworkTrust,
    session: SessionDependency,
    request: Request,
    _admin: AdminCsrfDependency,
) -> NetworkRead:
    network = await NetworkService(session, request.app.state.events).trust(
        str(network_id), adopt_legacy=payload.adopt_legacy, scope=payload.scope
    )
    state = request.app.state.active_network
    if state.network_id == network.id:
        # Effective immediately, not on the next probe cycle.
        state.trusted = True
        state.scope = network.scope
    return NetworkRead.model_validate(network)


@router.post("/networks/{network_id}/rename", response_model=NetworkRead)
async def rename_network(
    network_id: UUID,
    payload: NetworkRename,
    session: SessionDependency,
    request: Request,
    _admin: AdminCsrfDependency,
) -> NetworkRead:
    network = await NetworkService(session, request.app.state.events).rename(
        str(network_id), payload.name
    )
    return NetworkRead.model_validate(network)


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
