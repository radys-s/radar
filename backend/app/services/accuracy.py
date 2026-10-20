from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import ensure_utc
from app.ports.localization import CalibrationWindow, FingerprintMeasurement, LocalizationEnginePort
from app.repositories.calibrations import CalibrationRepository
from app.repositories.snapshots import DeviceRepository, SourceRepository
from app.repositories.zones import ZoneRepository
from app.schemas.accuracy import (
    AccuracyReport,
    ConfusionCell,
    DeviceAccuracy,
    ZoneAccuracy,
)
from app.schemas.locations import ZoneReference
from app.services.locations import LocationService

MIN_SESSIONS_PER_ZONE = 2


@dataclass(frozen=True, slots=True)
class SessionWindow:
    session_id: str
    window: CalibrationWindow


@dataclass(frozen=True, slots=True)
class Evaluation:
    """Outcome of holding each session out and locating it with the rest."""

    tested: int
    correct: int
    per_zone: dict[str, tuple[int, int]]
    confusion: Counter[tuple[str, str | None]]


class InsufficientData(Exception):
    pass


async def evaluate_sessions(
    engine: LocalizationEnginePort,
    device_id: str,
    sessions: list[SessionWindow],
) -> Evaluation:
    """Leave-one-session-out: a session is never judged by a model that saw it.

    Only sessions of zones with another session left over can be judged; the
    others still train the model. Scoring the same recordings the model was built
    from would report near-perfect accuracy that says nothing about a new visit.
    """
    per_zone_sessions: dict[str, int] = defaultdict(int)
    for item in sessions:
        per_zone_sessions[item.window.zone_id] += 1
    if len(per_zone_sessions) < 2:
        raise InsufficientData("at least two rooms with a completed calibration are needed")
    judged = [
        item for item in sessions if per_zone_sessions[item.window.zone_id] >= MIN_SESSIONS_PER_ZONE
    ]
    if not judged:
        raise InsufficientData(
            "no room has two completed calibrations yet; measure each room at least twice, "
            "at different times"
        )

    per_zone: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    confusion: Counter[tuple[str, str | None]] = Counter()
    for held_out in judged:
        training = tuple(
            item.window for item in sessions if item.session_id != held_out.session_id
        )
        estimate = await engine.estimate(
            device_id=device_id,
            current_measurements=held_out.window.measurements,
            calibration_windows=training,
            evaluated_at=held_out.window.window_end,
        )
        actual = held_out.window.zone_id
        predicted = estimate.zone_id if estimate.state == "located" else None
        counts = per_zone[actual]
        counts[0] += 1
        if predicted == actual:
            counts[1] += 1
        confusion[(actual, predicted)] += 1
    return Evaluation(
        tested=sum(tested for tested, _ in per_zone.values()),
        correct=sum(correct for _, correct in per_zone.values()),
        per_zone={zone: (tested, correct) for zone, (tested, correct) in per_zone.items()},
        confusion=confusion,
    )


class AccuracyService:
    def __init__(self, session: AsyncSession, engine: LocalizationEnginePort, network_id: str) -> None:
        self.devices = DeviceRepository(session)
        self.sources = SourceRepository(session)
        self.calibrations = CalibrationRepository(session)
        self.zones = ZoneRepository(session)
        self.engine = engine
        self.network_id = network_id

    async def report(self, *, include_probe_nodes: bool = True) -> AccuracyReport:
        """`include_probe_nodes=False` re-runs the evaluation as if no remote node
        existed, so the two reports show what a second vantage point is worth."""
        probe_nodes = await self.sources.active_probe_node_ids(self.network_id)
        zone_names = {zone.id: zone.name for zone in await self.zones.list_all(self.network_id)}
        results: list[DeviceAccuracy] = []
        for device in await self.devices.list_for_network(self.network_id):
            rows = await self.calibrations.completed_windows_for_device(device.id, self.network_id)
            if not rows:
                continue
            sessions = self._sessions(rows, probe_nodes, include_probe_nodes)
            try:
                evaluation = await evaluate_sessions(self.engine, device.id, sessions)
            except InsufficientData as error:
                results.append(
                    DeviceAccuracy(device_id=device.id, status="insufficient_data", reason=str(error))
                )
                continue
            results.append(self._read(device.id, evaluation, zone_names))
        return AccuracyReport(
            devices=results,
            probe_nodes_used=len(probe_nodes) if include_probe_nodes else 0,
        )

    @staticmethod
    def _sessions(
        rows, probe_nodes: frozenset[str] = frozenset(), include_probe_nodes: bool = True
    ) -> list[SessionWindow]:
        grouped: dict[tuple[str, str], list] = defaultdict(list)
        for session_id, zone_id, sample, source_id in rows:
            grouped[(session_id, zone_id)].append((sample, source_id))
        windows = []
        for (session_id, zone_id), items in grouped.items():
            kept = [
                (sample, source_id)
                for sample, source_id in items
                if include_probe_nodes or source_id not in probe_nodes
            ]
            if not kept:
                continue
            windows.append(
                SessionWindow(
                    session_id=session_id,
                    window=CalibrationWindow(
                        zone_id=zone_id,
                        window_end=max(ensure_utc(sample.captured_at) for sample, _ in kept),
                        measurements=tuple(
                            LocationService._measurement(sample, source_id, probe_nodes=probe_nodes)
                            for sample, source_id in kept
                        ),
                    ),
                )
            )
        return windows

    @staticmethod
    def _read(device_id: str, evaluation: Evaluation, zone_names: dict[str, str]) -> DeviceAccuracy:
        return DeviceAccuracy(
            device_id=device_id,
            status="evaluated",
            tested=evaluation.tested,
            correct=evaluation.correct,
            accuracy=evaluation.correct / evaluation.tested,
            zones=[
                ZoneAccuracy(
                    zone=ZoneReference(id=zone_id, name=zone_names.get(zone_id, "?")),
                    tested=tested,
                    correct=correct,
                    accuracy=correct / tested,
                )
                for zone_id, (tested, correct) in sorted(
                    evaluation.per_zone.items(), key=lambda item: zone_names.get(item[0], "")
                )
            ],
            confusion=[
                ConfusionCell(actual_zone_id=actual, predicted_zone_id=predicted, count=count)
                for (actual, predicted), count in sorted(
                    evaluation.confusion.items(), key=lambda item: (item[0][0], item[0][1] or "")
                )
            ],
        )
