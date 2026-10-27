from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol


@dataclass(frozen=True, slots=True)
class LinkFingerprint:
    band: str | None
    link_rate_mbps: float | None
    rx_rate_mbps: float | None
    tx_rate_mbps: float | None
    rtt_ms: float | None = None
    rtt_jitter_ms: float | None = None
    loss_ratio: float | None = None
    # BSSID -> dBm as heard by the device itself (own-device networks only).
    wifi: dict[str, float] | None = None


@dataclass(frozen=True, slots=True)
class FingerprintMeasurement:
    measurement_id: str
    source_id: str
    observed_at: datetime
    fingerprint: LinkFingerprint
    # True when `source_id` is a remote probe node: its latency is a separate
    # vantage point, not more of the same signal.
    probe_node: bool = False


@dataclass(frozen=True, slots=True)
class CalibrationWindow:
    zone_id: str
    window_end: datetime
    measurements: tuple[FingerprintMeasurement, ...]


@dataclass(frozen=True, slots=True)
class ZoneScore:
    zone_id: str
    score: float


@dataclass(frozen=True, slots=True)
class EngineEstimate:
    state: Literal["located", "unknown", "stale"]
    zone_id: str | None
    confidence: float | None
    alternatives: tuple[ZoneScore, ...]
    reason_codes: tuple[str, ...]
    method: str | None


class LocalizationEnginePort(Protocol):
    async def estimate(
        self,
        *,
        device_id: str,
        current_measurements: tuple[FingerprintMeasurement, ...],
        calibration_windows: tuple[CalibrationWindow, ...],
        evaluated_at: datetime,
    ) -> EngineEstimate: ...

