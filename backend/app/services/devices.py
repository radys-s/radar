from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.time import ensure_utc, utc_now
from app.db.models import Observation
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
