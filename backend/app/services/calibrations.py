from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time import ensure_utc, utc_now
from app.events import EventBroker
from app.repositories.calibrations import CalibrationRepository
from app.repositories.snapshots import DeviceRepository
from app.repositories.zones import ZoneRepository
from app.schemas.calibrations import CalibrationSessionCreate, CalibrationSessionRead


def _carries_signal(sample) -> bool:
    """A sample is usable when it carries any measured quantity.

    Router snapshots contribute link rates and probe snapshots contribute
    latency; either alone is a legitimate calibration sample.
    """
    return any(
        value is not None
        for value in (
            sample.link_rate_mbps,
            sample.rx_rate_mbps,
            sample.tx_rate_mbps,
            sample.rtt_ms,
            sample.loss_ratio,
        )
    )


class CalibrationService:
    minimum_samples_per_session = 4
    calibration_window_seconds = 30

    def __init__(self, session: AsyncSession, events: EventBroker) -> None:
        self.session = session
        self.events = events
        self.calibrations = CalibrationRepository(session)
        self.devices = DeviceRepository(session)
        self.zones = ZoneRepository(session)

    async def start(self, payload: CalibrationSessionCreate) -> CalibrationSessionRead:
        device_id = str(payload.device_id)
        zone_id = str(payload.zone_id)
        if await self.devices.get(device_id) is None:
            raise NotFoundError("device not found")
        if await self.zones.get(zone_id) is None:
            raise NotFoundError("zone not found")
        if await self.calibrations.get_active_for_device(device_id) is not None:
            raise ConflictError("device already has an active calibration session")
        calibration = await self.calibrations.create(device_id=device_id, zone_id=zone_id)
        await self.session.commit()
        self.events.publish("calibration.started", {"session_id": calibration.id})
        return await self._read(calibration)

    async def stop(self, session_id: str) -> CalibrationSessionRead:
        calibration = await self.calibrations.get(session_id)
        if calibration is None:
            raise NotFoundError("calibration session not found")
        if calibration.status != "active":
            raise ConflictError("calibration session is not active")
        samples = await self.calibrations.samples(calibration.id)
        sample_count = len(samples)
        usable_samples = [sample for sample in samples if _carries_signal(sample)]
        timestamps = [ensure_utc(sample.captured_at) for sample in usable_samples]
        window_sample_count = 0
        if timestamps:
            window_start = timestamps[-1].timestamp() - self.calibration_window_seconds
            window_sample_count = sum(timestamp.timestamp() >= window_start for timestamp in timestamps)
        if window_sample_count < self.minimum_samples_per_session:
            raise ValidationError(
                f"calibration session requires at least {self.minimum_samples_per_session} real snapshots "
                f"with visible link rates within {self.calibration_window_seconds} seconds; "
                "expand the target device detail in the BE550 client table"
            )
        calibration.status = "completed"
        calibration.stopped_at = utc_now()
        await self.session.commit()
        self.events.publish(
            "calibration.completed",
            {"session_id": calibration.id, "sample_count": sample_count},
        )
        return await self._read(calibration)

    async def list_sessions(self, device_id: str | None = None) -> list[CalibrationSessionRead]:
        if device_id is not None and await self.devices.get(device_id) is None:
            raise NotFoundError("device not found")
        return [
            await self._read(calibration)
            for calibration in await self.calibrations.list_sessions(device_id)
        ]

    async def _read(self, calibration) -> CalibrationSessionRead:
        samples = await self.calibrations.samples(calibration.id)
        return CalibrationSessionRead(
            id=calibration.id,
            device_id=calibration.device_id,
            zone_id=calibration.zone_id,
            status=calibration.status,
            started_at=calibration.started_at,
            stopped_at=calibration.stopped_at,
            sample_count=len(samples),
            usable_sample_count=sum(_carries_signal(sample) for sample in samples),
        )
