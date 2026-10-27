from __future__ import annotations

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time import ensure_utc, utc_now
from app.events import EventBroker
from app.repositories.calibrations import CalibrationRepository
from app.repositories.snapshots import DeviceRepository, SnapshotRepository
from app.repositories.zones import ZoneRepository
from app.schemas.calibrations import CalibrationSessionCreate, CalibrationSessionRead


def _carries_signal(sample) -> bool:
    """A sample is usable when it carries any measured quantity.

    Router snapshots contribute link rates and probe snapshots contribute
    latency; either alone is a legitimate calibration sample.
    """
    return bool(sample.wifi_scan) or any(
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

    def __init__(self, session: AsyncSession, events: EventBroker, network_id: str) -> None:
        self.session = session
        self.network_id = network_id
        self.events = events
        self.calibrations = CalibrationRepository(session)
        self.devices = DeviceRepository(session)
        self.snapshots = SnapshotRepository(session)
        self.zones = ZoneRepository(session)

    async def start(self, payload: CalibrationSessionCreate) -> CalibrationSessionRead:
        device_id = str(payload.device_id)
        zone_id = str(payload.zone_id)
        if await self.devices.get_in_network(device_id, self.network_id) is None:
            raise NotFoundError("device not found")
        zone = await self.zones.get(zone_id)
        if zone is None or zone.network_id != self.network_id:
            raise NotFoundError("zone not found")
        if await self.calibrations.get_active_for_device(device_id) is not None:
            # Uniqueness is per device, not per network, so a session left running
            # on another network also blocks this one - say so instead of hiding it.
            raise ConflictError(
                "device already has an active calibration session, possibly on another network"
            )
        calibration = await self.calibrations.create(device_id=device_id, zone_id=zone_id)
        await self.session.commit()
        self.events.publish("calibration.started", {"session_id": calibration.id})
        return await self._read(calibration)

    async def confirm(self, payload: CalibrationSessionCreate) -> CalibrationSessionRead:
        """"Yes, I'm here": label what the device measured over the last window as `zone`.

        Builds an already-completed session from the recent observations, so the
        user can teach the radar one room at a time without a start/stop dance.
        """
        device_id = str(payload.device_id)
        zone_id = str(payload.zone_id)
        if await self.devices.get_in_network(device_id, self.network_id) is None:
            raise NotFoundError("device not found")
        zone = await self.zones.get(zone_id)
        if zone is None or zone.network_id != self.network_id:
            raise NotFoundError("zone not found")
        if await self.calibrations.get_active_for_device(device_id) is not None:
            raise ConflictError("device has an active calibration session; stop it first")

        horizon = utc_now() - timedelta(seconds=self.calibration_window_seconds)
        recent = [
            observation
            for observation in await self.snapshots.history_for_device(device_id, self.network_id, 200)
            if ensure_utc(observation.captured_at) >= horizon and _carries_signal(observation)
        ]
        if len(recent) < self.minimum_samples_per_session:
            raise ValidationError(
                f"at least {self.minimum_samples_per_session} measurements from the last "
                f"{self.calibration_window_seconds} seconds are needed; wait a little and try again"
            )
        calibration = await self.calibrations.create(device_id=device_id, zone_id=zone_id)
        for observation in sorted(recent, key=lambda item: ensure_utc(item.captured_at)):
            await self.calibrations.add_sample_from_observation(calibration, observation)
        calibration.status = "completed"
        calibration.stopped_at = utc_now()
        await self.session.commit()
        self.events.publish(
            "calibration.completed",
            {"session_id": calibration.id, "sample_count": len(recent)},
        )
        return await self._read(calibration)

    async def stop(self, session_id: str) -> CalibrationSessionRead:
        calibration = await self.calibrations.get(session_id)
        zone = await self.zones.get(calibration.zone_id) if calibration is not None else None
        if calibration is None or zone is None or zone.network_id != self.network_id:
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
                f"calibration session requires at least {self.minimum_samples_per_session} measurements "
                f"(link rates, round-trip times or Wi-Fi signal) within {self.calibration_window_seconds} seconds; "
                "keep the device connected to this network and let the measurement run a little longer"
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
        if device_id is not None and await self.devices.get_in_network(device_id, self.network_id) is None:
            raise NotFoundError("device not found")
        return [
            await self._read(calibration)
            for calibration in await self.calibrations.list_sessions(self.network_id, device_id)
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
