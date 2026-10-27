from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CalibrationSample, CalibrationSession, Observation, Zone


class CalibrationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, session_id: str) -> CalibrationSession | None:
        return await self.session.get(CalibrationSession, session_id)

    async def get_active_for_device(
        self, device_id: str, network_id: str | None = None
    ) -> CalibrationSession | None:
        """The device's running calibration. A session belongs to the network of
        its zone; pass `network_id` to see only sessions that could take a sample
        recorded there, or omit it to find one running anywhere."""
        statement = select(CalibrationSession).where(
            CalibrationSession.device_id == device_id,
            CalibrationSession.status == "active",
        )
        if network_id is not None:
            statement = statement.join(Zone, Zone.id == CalibrationSession.zone_id).where(
                Zone.network_id == network_id
            )
        return await self.session.scalar(statement)

    async def create(self, *, device_id: str, zone_id: str) -> CalibrationSession:
        calibration = CalibrationSession(device_id=device_id, zone_id=zone_id, status="active")
        self.session.add(calibration)
        await self.session.flush()
        return calibration

    async def list_sessions(
        self, network_id: str, device_id: str | None = None
    ) -> list[CalibrationSession]:
        statement = (
            select(CalibrationSession)
            .join(Zone, Zone.id == CalibrationSession.zone_id)
            .where(Zone.network_id == network_id)
            .order_by(CalibrationSession.started_at.desc())
        )
        if device_id is not None:
            statement = statement.where(CalibrationSession.device_id == device_id)
        result = await self.session.scalars(statement)
        return list(result)

    async def add_sample_from_observation(self, calibration: CalibrationSession, observation) -> None:
        self.session.add(
            CalibrationSample(
                session_id=calibration.id,
                observation_id=observation.id,
                captured_at=observation.captured_at,
                band=observation.band,
                link_rate_mbps=observation.link_rate_mbps,
                rx_rate_mbps=observation.rx_rate_mbps,
                tx_rate_mbps=observation.tx_rate_mbps,
                rtt_ms=observation.rtt_ms,
                rtt_jitter_ms=observation.rtt_jitter_ms,
                loss_ratio=observation.loss_ratio,
                wifi_scan=observation.wifi_scan,
            )
        )
        await self.session.flush()

    async def sample_count(self, session_id: str) -> int:
        count = await self.session.scalar(
            select(func.count(CalibrationSample.id)).where(CalibrationSample.session_id == session_id)
        )
        return int(count or 0)

    async def sample_timestamps(self, session_id: str):
        result = await self.session.scalars(
            select(CalibrationSample.captured_at)
            .where(CalibrationSample.session_id == session_id)
            .order_by(CalibrationSample.captured_at.asc())
        )
        return list(result)

    async def samples(self, session_id: str) -> list[CalibrationSample]:
        result = await self.session.scalars(
            select(CalibrationSample)
            .where(CalibrationSample.session_id == session_id)
            .order_by(CalibrationSample.captured_at.asc())
        )
        return list(result)

    async def completed_windows_for_device(self, device_id: str, network_id: str):
        result = await self.session.execute(
            select(
                CalibrationSession.id,
                CalibrationSession.zone_id,
                CalibrationSample,
                Observation.source_id,
            )
            .join(CalibrationSample, CalibrationSample.session_id == CalibrationSession.id)
            .join(Observation, Observation.id == CalibrationSample.observation_id)
            .join(Zone, Zone.id == CalibrationSession.zone_id)
            .where(
                CalibrationSession.device_id == device_id,
                CalibrationSession.status == "completed",
                Zone.network_id == network_id,
            )
            .order_by(CalibrationSample.captured_at.asc())
        )
        return list(result.all())

    async def completed_zone_count(self, device_id: str, network_id: str) -> int:
        count = await self.session.scalar(
            select(func.count(func.distinct(CalibrationSession.zone_id)))
            .join(Zone, Zone.id == CalibrationSession.zone_id)
            .where(
                CalibrationSession.device_id == device_id,
                CalibrationSession.status == "completed",
                Zone.network_id == network_id,
            )
        )
        return int(count or 0)
