from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import ensure_utc
from app.db.models import Device, Observation, SnapshotBatch, Source


class SourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_key(self, source_key: str) -> Source | None:
        return await self.session.scalar(select(Source).where(Source.source_key == source_key))

    async def create(self, *, source_key: str, name: str, kind: str) -> Source:
        source = Source(source_key=source_key, name=name, kind=kind)
        self.session.add(source)
        await self.session.flush()
        return source


@dataclass(frozen=True, slots=True)
class NetworkDevice:
    """A device as seen from one network - plain data, so nobody can mutate the
    ORM row by accident while holding a per-network view of it."""

    id: str
    mac: str
    reported_name: str | None
    first_seen_at: datetime
    last_seen_at: datetime


class DeviceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, device_id: str) -> Device | None:
        return await self.session.get(Device, device_id)

    async def get_by_mac(self, mac: str) -> Device | None:
        return await self.session.scalar(select(Device).where(Device.mac == mac))

    async def upsert_seen(
        self, *, mac: str, reported_name: str | None, captured_at
    ) -> Device:
        device = await self.get_by_mac(mac)
        if device is None:
            device = Device(
                mac=mac,
                reported_name=reported_name,
                first_seen_at=captured_at,
                last_seen_at=captured_at,
            )
            self.session.add(device)
            await self.session.flush()
            return device

        if captured_at < ensure_utc(device.first_seen_at):
            device.first_seen_at = captured_at
        if captured_at > ensure_utc(device.last_seen_at):
            device.last_seen_at = captured_at
            if reported_name is not None:
                device.reported_name = reported_name
        elif device.reported_name is None and reported_name is not None:
            device.reported_name = reported_name
        return device

    async def list_all(self) -> list[Device]:
        result = await self.session.scalars(select(Device).order_by(Device.last_seen_at.desc()))
        return list(result)

    async def list_for_network(
        self, network_id: str, *, device_id: str | None = None
    ) -> list[NetworkDevice]:
        """Devices with at least one observation on `network_id`.

        Seen-times are computed from that network's own observations. A device's
        global `last_seen_at` would make a phone seen at home this morning look
        freshly present on every other network.
        """
        statement = (
            select(
                Device,
                func.min(Observation.captured_at),
                func.max(Observation.captured_at),
            )
            .join(Observation, Observation.device_id == Device.id)
            .where(Observation.network_id == network_id)
            .group_by(Device.id)
            .order_by(func.max(Observation.captured_at).desc())
        )
        if device_id is not None:
            statement = statement.where(Device.id == device_id)
        rows = await self.session.execute(statement)
        return [
            NetworkDevice(
                id=device.id,
                mac=device.mac,
                reported_name=device.reported_name,
                first_seen_at=first,
                last_seen_at=last,
            )
            for device, first, last in rows.all()
        ]

    async def get_in_network(self, device_id: str, network_id: str) -> NetworkDevice | None:
        found = await self.list_for_network(network_id, device_id=device_id)
        return found[0] if found else None


class SnapshotRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_idempotency(self, source_id: str, idempotency_key: str) -> SnapshotBatch | None:
        return await self.session.scalar(
            select(SnapshotBatch).where(
                SnapshotBatch.source_id == source_id,
                SnapshotBatch.idempotency_key == idempotency_key,
            )
        )

    async def create_batch(
        self, *, source_id: str, idempotency_key: str, captured_at
    ) -> SnapshotBatch:
        batch = SnapshotBatch(
            source_id=source_id,
            idempotency_key=idempotency_key,
            captured_at=captured_at,
        )
        self.session.add(batch)
        await self.session.flush()
        return batch

    async def count_observations(self, batch_id: str) -> int:
        count = await self.session.scalar(
            select(func.count(Observation.id)).where(Observation.snapshot_batch_id == batch_id)
        )
        return int(count or 0)

    async def add_observation(self, **values) -> Observation:
        observation = Observation(**values)
        self.session.add(observation)
        await self.session.flush()
        return observation

    async def latest_for_device(self, device_id: str, network_id: str) -> Observation | None:
        return await self.session.scalar(
            select(Observation)
            .where(Observation.device_id == device_id, Observation.network_id == network_id)
            .order_by(Observation.captured_at.desc())
            .limit(1)
        )

    async def history_for_device(
        self, device_id: str, network_id: str, limit: int
    ) -> list[Observation]:
        result = await self.session.scalars(
            select(Observation)
            .where(Observation.device_id == device_id, Observation.network_id == network_id)
            .order_by(Observation.captured_at.desc())
            .limit(limit)
        )
        return list(result)

    async def window_for_device(
        self, device_id: str, network_id: str, captured_after
    ) -> list[Observation]:
        result = await self.session.scalars(
            select(Observation)
            .where(
                Observation.device_id == device_id,
                Observation.network_id == network_id,
                Observation.captured_at >= captured_after,
            )
            .order_by(Observation.captured_at.asc())
        )
        return list(result)

