from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.events import EventBroker
from app.repositories.calibrations import CalibrationRepository
from app.repositories.snapshots import DeviceRepository, SnapshotRepository, SourceRepository
from app.schemas.snapshots import SnapshotCreate, SnapshotCreated


class SnapshotService:
    def __init__(self, session: AsyncSession, events: EventBroker) -> None:
        self.session = session
        self.events = events
        self.sources = SourceRepository(session)
        self.devices = DeviceRepository(session)
        self.snapshots = SnapshotRepository(session)
        self.calibrations = CalibrationRepository(session)

    async def ingest(self, payload: SnapshotCreate, network_id: str) -> SnapshotCreated:
        source = await self.sources.get_by_key(payload.source.source_key)
        if source is not None and source.kind != payload.source.kind:
            raise ConflictError("source_key is already registered with a different kind")
        if source is None and payload.source.kind == "remote_probe":
            # A remote node exists only after an admin registered it; ingest never invents one.
            raise ConflictError("remote probe nodes must be registered first")
        if source is None:
            source = await self.sources.create(
                source_key=payload.source.source_key,
                name=payload.source.name,
                kind=payload.source.kind,
            )

        existing = await self.snapshots.get_by_idempotency(source.id, payload.idempotency_key)
        if existing is not None:
            return SnapshotCreated(
                snapshot_id=existing.id,
                idempotency_key=existing.idempotency_key,
                captured_at=existing.captured_at,
                observation_count=await self.snapshots.count_observations(existing.id),
                duplicate=True,
            )

        try:
            batch = await self.snapshots.create_batch(
                source_id=source.id,
                idempotency_key=payload.idempotency_key,
                captured_at=payload.captured_at,
            )
            for client in payload.clients:
                device = await self.devices.upsert_seen(
                    mac=client.mac,
                    reported_name=client.reported_name,
                    captured_at=payload.captured_at,
                )
                observation = await self.snapshots.add_observation(
                    snapshot_batch_id=batch.id,
                    source_id=source.id,
                    device_id=device.id,
                    network_id=network_id,
                    captured_at=payload.captured_at,
                    ip=client.ip,
                    reported_name=client.reported_name,
                    band=client.band,
                    link_rate_mbps=client.link_rate_mbps,
                    rx_rate_mbps=client.rx_rate_mbps,
                    tx_rate_mbps=client.tx_rate_mbps,
                    connected_seconds=client.connected_seconds,
                    active=client.active,
                    rtt_ms=client.rtt_ms,
                    rtt_jitter_ms=client.rtt_jitter_ms,
                    loss_ratio=client.loss_ratio,
                    wifi_scan=client.wifi_scan,
                )
                active_session = await self.calibrations.get_active_for_device(device.id, network_id)
                if active_session is not None:
                    await self.calibrations.add_sample_from_observation(active_session, observation)
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            source = await self.sources.get_by_key(payload.source.source_key)
            existing = (
                await self.snapshots.get_by_idempotency(source.id, payload.idempotency_key)
                if source is not None
                else None
            )
            if existing is None:
                raise
            return SnapshotCreated(
                snapshot_id=existing.id,
                idempotency_key=existing.idempotency_key,
                captured_at=existing.captured_at,
                observation_count=await self.snapshots.count_observations(existing.id),
                duplicate=True,
            )

        self.events.publish(
            "snapshot.created",
            {
                "snapshot_id": batch.id,
                "observation_count": len(payload.clients),
            },
            payload.captured_at,
        )
        return SnapshotCreated(
            snapshot_id=batch.id,
            idempotency_key=batch.idempotency_key,
            captured_at=batch.captured_at,
            observation_count=len(payload.clients),
            duplicate=False,
        )

