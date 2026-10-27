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

    async def get_by_token_hash(self, token_hash: str) -> Source | None:
        return await self.session.scalar(select(Source).where(Source.token_hash == token_hash))

    async def create(
        self,
        *,
        source_key: str,
        name: str,
        kind: str,
        token_hash: str | None = None,
        network_id: str | None = None,
    ) -> Source:
        source = Source(
            source_key=source_key,
            name=name,
            kind=kind,
            token_hash=token_hash,
            network_id=network_id,
        )
        self.session.add(source)
        await self.session.flush()
        return source

    async def active_probe_node_ids(self, network_id: str) -> frozenset[str]:
        """Remote nodes that have reported on `network_id` - a node with no data adds nothing."""
        rows = await self.session.scalars(
            select(Source.id)
            .join(Observation, Observation.source_id == Source.id)
            .where(Source.kind == "remote_probe", Observation.network_id == network_id)
            .group_by(Source.id)
        )
        return frozenset(rows)

    async def list_remote_probes(self) -> list[tuple[Source, datetime | None]]:
        rows = await self.session.execute(
            select(Source, func.max(Observation.captured_at))
            .outerjoin(Observation, Observation.source_id == Source.id)
            .where(Source.kind == "remote_probe")
            .group_by(Source.id)
            .order_by(Source.created_at)
        )
        return [(source, last_seen) for source, last_seen in rows.all()]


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
        while device is not None and device.merged_into_id is not None:
            # A merged MAC reports as the device it was merged into.
            device = await self.get(device.merged_into_id)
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
            .where(Observation.network_id == network_id, Device.merged_into_id.is_(None))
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

    async def latest_addresses(self, network_id: str) -> list[tuple[str, str]]:
        """(mac, ip) of every device on `network_id`, from its newest observation with an IP."""
        newest = (
            select(Observation.device_id, func.max(Observation.captured_at).label("at"))
            .where(Observation.network_id == network_id, Observation.ip.is_not(None))
            .group_by(Observation.device_id)
            .subquery()
        )
        rows = await self.session.execute(
            select(Device.mac, Observation.ip)
            .join(Observation, Observation.device_id == Device.id)
            .join(
                newest,
                (newest.c.device_id == Observation.device_id) & (newest.c.at == Observation.captured_at),
            )
            .where(Observation.network_id == network_id, Observation.ip.is_not(None))
            .group_by(Device.mac)
            .order_by(Device.mac)
        )
        return [(mac, ip) for mac, ip in rows.all()]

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

