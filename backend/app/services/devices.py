from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.time import ensure_utc, utc_now
from app.db.models import CalibrationSession, Observation
from app.repositories.snapshots import DeviceRepository, SnapshotRepository
from app.schemas.devices import DeviceHistory, DeviceRead
from app.schemas.snapshots import ObservationRead


class DeviceService:
    def __init__(self, session: AsyncSession, network_id: str, *, stale_after_seconds: int) -> None:
        self.devices = DeviceRepository(session)
        self.snapshots = SnapshotRepository(session)
        self.session = session
        self.network_id = network_id
        self.stale_after = timedelta(seconds=stale_after_seconds)

    async def list_devices(self) -> list[DeviceRead]:
        devices = await self.devices.list_for_network(self.network_id)
        if not devices:
            return []

        # Single query to get latest observation for all devices
        device_ids = [d.id for d in devices]
        subq = (
            select(
                Observation.device_id,
                func.max(Observation.captured_at).label("max_captured"),
            )
            .where(
                Observation.device_id.in_(device_ids),
                Observation.network_id == self.network_id,
            )
            .group_by(Observation.device_id)
            .subquery()
        )
        latest_obs = await self.session.scalars(
            select(Observation)
            .join(
                subq,
                (Observation.device_id == subq.c.device_id)
                & (Observation.captured_at == subq.c.max_captured),
            )
            .where(Observation.network_id == self.network_id)
        )
        latest_by_device: dict[str, Observation] = {obs.device_id: obs for obs in latest_obs}

        now = utc_now()
        response: list[DeviceRead] = []
        for device in devices:
            latest = latest_by_device.get(device.id)
            is_fresh = (
                latest is not None
                and now - ensure_utc(latest.captured_at) <= self.stale_after
            )
            response.append(
                DeviceRead(
                    id=device.id,
                    mac=device.mac,
                    reported_name=device.reported_name,
                    first_seen_at=device.first_seen_at,
                    last_seen_at=device.last_seen_at,
                    last_ip=latest.ip if latest else None,
                    last_band=latest.band if latest else None,
                    last_link_rate_mbps=latest.link_rate_mbps if latest else None,
                    last_rx_rate_mbps=latest.rx_rate_mbps if latest else None,
                    last_tx_rate_mbps=latest.tx_rate_mbps if latest else None,
                    active=latest.active if is_fresh else False,
                )
            )
        return response

    async def history(self, device_id: str, limit: int) -> DeviceHistory:
        device = await self.devices.get_in_network(device_id, self.network_id)
        if device is None:
            raise NotFoundError("device not found")
        observations = await self.snapshots.history_for_device(device_id, self.network_id, limit)
        return DeviceHistory(
            device_id=device.id,
            observations=[ObservationRead.model_validate(observation) for observation in observations],
        )

    async def merge(self, source_id: str, target_id: str) -> DeviceRead:
        """Declare `source_id` to be the same hardware as `target_id`.

        Phones rotate their MAC, so one device shows up as several. Its history
        and calibration move to the target; the old MAC keeps resolving to the
        target for every future observation.
        """
        if source_id == target_id:
            raise ConflictError("a device cannot be merged into itself")
        source = await self.devices.get(source_id)
        target = await self.devices.get(target_id)
        if source is None or target is None:
            raise NotFoundError("device not found")
        if source.merged_into_id is not None or target.merged_into_id is not None:
            raise ConflictError("device is already merged")
        for device in (source, target):
            if await self.devices.get_in_network(device.id, self.network_id) is None:
                raise NotFoundError("device not found")

        # Both MACs seen in one snapshot already have an observation each there;
        # the source's duplicate stays behind rather than overwrite the target's.
        taken = select(Observation.snapshot_batch_id).where(Observation.device_id == target.id)
        await self.session.execute(
            update(Observation)
            .where(
                Observation.device_id == source.id,
                Observation.snapshot_batch_id.not_in(taken),
            )
            .values(device_id=target.id)
        )
        # Only one active session per device may exist.
        target_active = await self.session.scalar(
            select(CalibrationSession.id).where(
                CalibrationSession.device_id == target.id, CalibrationSession.status == "active"
            )
        )
        if target_active is not None:
            await self.session.execute(
                update(CalibrationSession)
                .where(CalibrationSession.device_id == source.id, CalibrationSession.status == "active")
                .values(status="cancelled", stopped_at=utc_now())
            )
        await self.session.execute(
            update(CalibrationSession)
            .where(CalibrationSession.device_id == source.id)
            .values(device_id=target.id)
        )

        if ensure_utc(source.first_seen_at) < ensure_utc(target.first_seen_at):
            target.first_seen_at = source.first_seen_at
        if ensure_utc(source.last_seen_at) > ensure_utc(target.last_seen_at):
            target.last_seen_at = source.last_seen_at
        if target.reported_name is None:
            target.reported_name = source.reported_name
        source.merged_into_id = target.id
        await self.session.commit()
        target_id = target.id
        listed = await self.list_devices()
        return next(item for item in listed if str(item.id) == target_id)
