from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.time import ensure_utc, utc_now
from app.ports.localization import (
    CalibrationWindow,
    FingerprintMeasurement,
    LinkFingerprint,
    LocalizationEnginePort,
)
from app.repositories.calibrations import CalibrationRepository
from app.repositories.snapshots import (
    DeviceRepository,
    NetworkDevice,
    SnapshotRepository,
    SourceRepository,
)
from app.localization.proximity import QualitySample, proximity
from app.repositories.zones import ZoneRepository
from app.schemas.locations import LocationAlternative, LocationEstimate, ZoneReference


PROXIMITY_HISTORY_LIMIT = 500


class LocationService:
    def __init__(
        self,
        session: AsyncSession,
        engine: LocalizationEnginePort,
        network_id: str,
        *,
        stale_after_seconds: int,
        window_seconds: int,
    ) -> None:
        self.devices = DeviceRepository(session)
        self.snapshots = SnapshotRepository(session)
        self.sources = SourceRepository(session)
        self.calibrations = CalibrationRepository(session)
        self.zones = ZoneRepository(session)
        self.engine = engine
        self.network_id = network_id
        self.stale_after_seconds = stale_after_seconds
        self.window_seconds = window_seconds

    async def list_estimates(self) -> list[LocationEstimate]:
        return [await self._estimate(device) for device in await self.devices.list_for_network(self.network_id)]

    async def get_estimate(self, device_id: str) -> LocationEstimate:
        device = await self.devices.get_in_network(device_id, self.network_id)
        if device is None:
            raise NotFoundError("device not found")
        return await self._estimate(device)

    async def _estimate(self, device: NetworkDevice) -> LocationEstimate:
        last_seen_at = ensure_utc(device.last_seen_at)
        evaluated_at = utc_now()
        if evaluated_at - last_seen_at > timedelta(seconds=self.stale_after_seconds):
            return self._unavailable(device.id, "stale", last_seen_at, ["DEVICE_OFFLINE"])
        # Same anchor the engine uses for its feature window, so the rows fetched
        # here are exactly the rows the extractor will keep.
        observations = await self.snapshots.window_for_device(
            device.id,
            self.network_id,
            last_seen_at - timedelta(seconds=self.window_seconds),
        )
        estimated_proximity = proximity(
            [self._quality(observation) for observation in observations],
            [
                self._quality(row)
                for row in await self.snapshots.history_for_device(
                    device.id, self.network_id, PROXIMITY_HISTORY_LIMIT
                )
            ],
        )

        if await self.calibrations.completed_zone_count(device.id, self.network_id) < 2:
            return self._unavailable(
                device.id,
                "unknown",
                last_seen_at,
                ["MODEL_NOT_READY"],
                proximity=estimated_proximity,
            )

        probe_nodes = await self.sources.active_probe_node_ids(self.network_id)
        current_measurements = tuple(
            self._measurement(observation, probe_nodes=probe_nodes) for observation in observations
        )

        grouped_rows: dict[tuple[str, str], list[tuple[object, str]]] = defaultdict(list)
        for session_id, zone_id, sample, source_id in await self.calibrations.completed_windows_for_device(device.id, self.network_id):
            grouped_rows[(session_id, zone_id)].append((sample, source_id))
        calibration_windows = tuple(
            CalibrationWindow(
                zone_id=zone_id,
                window_end=max(ensure_utc(sample.captured_at) for sample, _ in rows),
                measurements=tuple(
                    self._measurement(sample, source_id, probe_nodes=probe_nodes)
                    for sample, source_id in rows
                ),
            )
            for (_, zone_id), rows in grouped_rows.items()
        )

        # With a single calibration session per zone the robust scaler has only one
        # value per zone to work with, so every discriminating feature collapses to
        # the same magnitude and confidence stops describing how far apart the
        # rooms really are. The estimate is still the best guess available, but it
        # is flagged so the UI can say so instead of quietly overselling it.
        sessions_per_zone: dict[str, set[str]] = defaultdict(set)
        for session_id, zone_id in grouped_rows:
            sessions_per_zone[zone_id].add(session_id)
        thin_calibration = any(
            len(sessions) < 2 for sessions in sessions_per_zone.values()
        )

        result = await self.engine.estimate(
            device_id=device.id,
            current_measurements=current_measurements,
            calibration_windows=calibration_windows,
            evaluated_at=evaluated_at,
        )
        if result.state != "located":
            return self._unavailable(
                device.id,
                result.state,
                last_seen_at,
                list(result.reason_codes),
                proximity=estimated_proximity,
            )
        if result.zone_id is None or result.confidence is None or result.method != "link_fingerprint_v1":
            raise ValueError("localization engine violated the located estimate contract")

        zone = await self.zones.get(result.zone_id)
        if zone is None:
            raise ValueError("localization engine returned an unknown zone")
        alternatives: list[LocationAlternative] = []
        for candidate in result.alternatives:
            candidate_zone = await self.zones.get(candidate.zone_id)
            if candidate_zone is None:
                raise ValueError("localization engine returned an unknown alternative zone")
            alternatives.append(
                LocationAlternative(
                    zone=ZoneReference(id=candidate_zone.id, name=candidate_zone.name),
                    score=candidate.score,
                )
            )
        reason_codes = list(result.reason_codes)
        if thin_calibration and "THIN_CALIBRATION" not in reason_codes:
            reason_codes.append("THIN_CALIBRATION")
        return LocationEstimate(
            device_id=device.id,
            state="located",
            zone=ZoneReference(id=zone.id, name=zone.name),
            confidence=result.confidence,
            alternatives=alternatives,
            method="link_fingerprint_v1",
            last_seen_at=last_seen_at,
            reason_codes=reason_codes,
            proximity=estimated_proximity.value if estimated_proximity else None,
            proximity_basis=estimated_proximity.basis if estimated_proximity else None,
        )

    @staticmethod
    def _quality(observation) -> QualitySample:
        return QualitySample.from_rates(
            link_rate_mbps=observation.link_rate_mbps,
            rx_rate_mbps=observation.rx_rate_mbps,
            tx_rate_mbps=observation.tx_rate_mbps,
            rtt_ms=observation.rtt_ms,
            loss_ratio=observation.loss_ratio,
        )

    @staticmethod
    def _measurement(
        value, source_id: str | None = None, *, probe_nodes: frozenset[str] = frozenset()
    ) -> FingerprintMeasurement:
        source_id = source_id or value.source_id
        return FingerprintMeasurement(
            measurement_id=value.observation_id if hasattr(value, "observation_id") else value.id,
            source_id=source_id,
            probe_node=source_id in probe_nodes,
            observed_at=ensure_utc(value.captured_at),
            fingerprint=LinkFingerprint(
                band=value.band,
                link_rate_mbps=value.link_rate_mbps,
                rx_rate_mbps=value.rx_rate_mbps,
                tx_rate_mbps=value.tx_rate_mbps,
                rtt_ms=value.rtt_ms,
                rtt_jitter_ms=value.rtt_jitter_ms,
                loss_ratio=value.loss_ratio,
                wifi=value.wifi_scan or None,
            ),
        )

    @staticmethod
    def _unavailable(
        device_id: str,
        state: str,
        last_seen_at,
        reason_codes: list[str],
        *,
        proximity=None,
    ) -> LocationEstimate:
        return LocationEstimate(
            device_id=device_id,
            state=state,
            zone=None,
            confidence=None,
            alternatives=[],
            method=None,
            last_seen_at=last_seen_at,
            reason_codes=reason_codes,
            proximity=proximity.value if proximity else None,
            proximity_basis=proximity.basis if proximity else None,
        )

