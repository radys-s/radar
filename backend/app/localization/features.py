from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from statistics import median, pstdev
from typing import Final, Literal, Protocol, Sequence
from uuid import UUID

from app.core.statistics import interquartile_range

from .models import (
    LINK_FINGERPRINT_METHOD,
    MeasurementV1,
    ReasonCode,
    SCHEMA_VERSION_V1,
    SignalKind,
    WifiBand,
    require_utc,
)


RSSI_METHOD: Final = "rssi_v1"
WINDOW_DURATION: Final = timedelta(seconds=30)
MINIMUM_WINDOW_SAMPLES: Final = 4


class FeatureExtractionError(ValueError):
    def __init__(self, reason_code: ReasonCode, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


@dataclass(frozen=True, slots=True)
class FeatureVectorV1:
    device_id: UUID
    method: str
    window_start: datetime
    window_end: datetime
    feature_names: tuple[str, ...]
    values: tuple[float | None, ...]
    sample_count: int
    schema_version: Literal["1.0"] = field(default=SCHEMA_VERSION_V1, init=False)

    def __post_init__(self) -> None:
        require_utc(self.window_start, "window_start")
        require_utc(self.window_end, "window_end")
        if self.window_start > self.window_end:
            raise ValueError("window_start must not be after window_end")
        if len(self.feature_names) != len(self.values):
            raise ValueError("feature_names and values must have equal lengths")
        if len(set(self.feature_names)) != len(self.feature_names):
            raise ValueError("feature_names must be unique")
        if self.sample_count < 0:
            raise ValueError("sample_count must be non-negative")
        for value in self.values:
            if value is not None and not math.isfinite(value):
                raise ValueError("feature values must be finite or None")

    def as_dict(self) -> dict[str, float | None]:
        return dict(zip(self.feature_names, self.values, strict=True))


class FeatureExtractor(Protocol):
    method: str

    def extract(
        self,
        *,
        device_id: UUID,
        measurements: Sequence[MeasurementV1],
        window_end: datetime,
    ) -> FeatureVectorV1: ...


@dataclass(frozen=True, slots=True)
class RssiSample:
    receiver_id: str
    observed_at: datetime
    rssi_dbm: float

    def __post_init__(self) -> None:
        require_utc(self.observed_at, "observed_at")
        if not math.isfinite(self.rssi_dbm) or not -110.0 <= self.rssi_dbm <= -10.0:
            raise ValueError("rssi_dbm must be between -110 and -10 dBm")


@dataclass(frozen=True, slots=True)
class SmoothedRssiSample:
    receiver_id: str
    observed_at: datetime
    raw_rssi_dbm: float
    median_rssi_dbm: float
    ewma_rssi_dbm: float


class RssiSmoother:
    def __init__(
        self,
        *,
        median_window_size: int = 5,
        ewma_half_life: timedelta = timedelta(seconds=8),
        reset_gap: timedelta = timedelta(seconds=30),
    ) -> None:
        if median_window_size < 1:
            raise ValueError("median_window_size must be positive")
        if ewma_half_life <= timedelta(0):
            raise ValueError("ewma_half_life must be positive")
        if reset_gap <= timedelta(0):
            raise ValueError("reset_gap must be positive")
        self._median_window_size = median_window_size
        self._half_life_seconds = ewma_half_life.total_seconds()
        self._reset_gap = reset_gap

    def smooth(self, samples: Sequence[RssiSample]) -> tuple[SmoothedRssiSample, ...]:
        grouped: dict[str, list[RssiSample]] = {}
        for sample in samples:
            grouped.setdefault(sample.receiver_id, []).append(sample)

        smoothed: list[SmoothedRssiSample] = []
        for receiver_id in sorted(grouped):
            history: deque[float] = deque(maxlen=self._median_window_size)
            previous_at: datetime | None = None
            previous_ewma: float | None = None

            for sample in sorted(grouped[receiver_id], key=lambda item: item.observed_at):
                if previous_at is not None and sample.observed_at - previous_at > self._reset_gap:
                    history.clear()
                    previous_ewma = None

                history.append(sample.rssi_dbm)
                median_value = float(median(history))
                if previous_at is None or previous_ewma is None:
                    ewma_value = median_value
                else:
                    elapsed_seconds = (sample.observed_at - previous_at).total_seconds()
                    alpha = 1.0 - math.exp(
                        -math.log(2.0) * elapsed_seconds / self._half_life_seconds
                    )
                    ewma_value = previous_ewma + alpha * (median_value - previous_ewma)

                smoothed.append(
                    SmoothedRssiSample(
                        receiver_id=receiver_id,
                        observed_at=sample.observed_at,
                        raw_rssi_dbm=sample.rssi_dbm,
                        median_rssi_dbm=median_value,
                        ewma_rssi_dbm=ewma_value,
                    )
                )
                previous_at = sample.observed_at
                previous_ewma = ewma_value

        return tuple(sorted(smoothed, key=lambda item: (item.observed_at, item.receiver_id)))


def _slope(samples: Sequence[SmoothedRssiSample]) -> float:
    if len(samples) < 2:
        return 0.0
    origin = samples[0].observed_at
    xs = [(sample.observed_at - origin).total_seconds() for sample in samples]
    ys = [sample.ewma_rssi_dbm for sample in samples]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator == 0.0:
        return 0.0
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / denominator


class RssiFeatureExtractor:
    method = RSSI_METHOD

    def __init__(
        self,
        *,
        smoother: RssiSmoother | None = None,
        window_duration: timedelta = WINDOW_DURATION,
    ) -> None:
        if window_duration <= timedelta(0):
            raise ValueError("window_duration must be positive")
        self._smoother = smoother or RssiSmoother()
        self._window_duration = window_duration

    @property
    def window_duration(self) -> timedelta:
        return self._window_duration

    def extract(
        self,
        *,
        device_id: UUID,
        measurements: Sequence[MeasurementV1],
        window_end: datetime,
    ) -> FeatureVectorV1:
        require_utc(window_end, "window_end")
        window_start = window_end - self._window_duration
        samples = [
            RssiSample(signal.receiver_id, measurement.observed_at, float(signal.rssi_dbm))
            for measurement in measurements
            if measurement.device_id == device_id
            and window_start <= measurement.observed_at <= window_end
            for signal in measurement.signals
            if signal.kind is SignalKind.RSSI and signal.rssi_dbm is not None
        ]
        if not samples:
            raise FeatureExtractionError(ReasonCode.RSSI_UNAVAILABLE, "no RSSI in the causal window")
        if len(samples) < MINIMUM_WINDOW_SAMPLES:
            raise FeatureExtractionError(
                ReasonCode.INSUFFICIENT_SAMPLES,
                f"at least {MINIMUM_WINDOW_SAMPLES} RSSI samples are required",
            )

        smoothed = self._smoother.smooth(samples)
        values = [sample.ewma_rssi_dbm for sample in smoothed]
        feature_names = (
            "rssi_ewma_last",
            "rssi_median",
            "rssi_iqr",
            "rssi_stddev",
            "rssi_min",
            "rssi_max",
            "rssi_slope_dbm_per_second",
        )
        return FeatureVectorV1(
            device_id=device_id,
            method=self.method,
            window_start=window_start,
            window_end=window_end,
            feature_names=feature_names,
            values=(
                values[-1],
                float(median(values)),
                interquartile_range(values),
                pstdev(values),
                min(values),
                max(values),
                _slope(smoothed),
            ),
            sample_count=len(samples),
        )


LINK_FINGERPRINT_FEATURE_NAMES: Final = (
    "link_rate_median",
    "link_rate_iqr",
    "link_rate_missing",
    "rx_rate_median",
    "rx_rate_iqr",
    "rx_rate_missing",
    "tx_rate_median",
    "tx_rate_iqr",
    "tx_rate_missing",
    # Active probe columns. A weak path retransmits, and that shows up as
    # latency, jitter and loss long before the negotiated rate reacts.
    "rtt_median",
    "rtt_iqr",
    "rtt_missing",
    "jitter_median",
    "jitter_iqr",
    "jitter_missing",
    "loss_median",
    "loss_iqr",
    "loss_missing",
    "band_2_4_ghz",
    "band_5_ghz",
    "band_6_ghz",
    "band_missing",
)


_NODE_FEATURE_SUFFIXES: Final = (
    "rtt_median",
    "rtt_iqr",
    "rtt_missing",
    "jitter_median",
    "jitter_iqr",
    "jitter_missing",
    "loss_median",
    "loss_iqr",
    "loss_missing",
)


def link_fingerprint_feature_names(probe_node_count: int = 0) -> tuple[str, ...]:
    """Feature schema for a given number of extra probe nodes.

    Without extra nodes this is exactly the base schema, so models and
    calibrations made before nodes existed stay valid.
    """
    return LINK_FINGERPRINT_FEATURE_NAMES + tuple(
        f"node{index}_{suffix}"
        for index in range(1, probe_node_count + 1)
        for suffix in _NODE_FEATURE_SUFFIXES
    )


def _aggregate_optional(values: Sequence[float | None]) -> tuple[float | None, float | None, float]:
    present = [value for value in values if value is not None]
    if not present:
        return None, None, 1.0
    return float(median(present)), interquartile_range(present), 0.0


class LinkFingerprintFeatureExtractor:
    """Pools router and local-probe signals; remote probe nodes each get their own
    latency columns, because a second vantage point is only useful if its
    measurements stay separate from the first one's.

    `probe_node_ids` is the fixed, ordered list of remote nodes (receiver ids).
    A node with no data in the window yields `_missing` flags, never an error.
    """

    method = LINK_FINGERPRINT_METHOD

    def __init__(
        self,
        *,
        window_duration: timedelta = WINDOW_DURATION,
        probe_node_ids: Sequence[str] = (),
    ) -> None:
        if window_duration <= timedelta(0):
            raise ValueError("window_duration must be positive")
        self._window_duration = window_duration
        self._probe_node_ids = tuple(probe_node_ids)
        if len(set(self._probe_node_ids)) != len(self._probe_node_ids):
            raise ValueError("probe_node_ids must be unique")

    @property
    def window_duration(self) -> timedelta:
        return self._window_duration

    def extract(
        self,
        *,
        device_id: UUID,
        measurements: Sequence[MeasurementV1],
        window_end: datetime,
    ) -> FeatureVectorV1:
        require_utc(window_end, "window_end")
        window_start = window_end - self._window_duration
        signals = [
            signal
            for measurement in measurements
            if measurement.device_id == device_id
            and window_start <= measurement.observed_at <= window_end
            for signal in measurement.signals
            if signal.kind is SignalKind.LINK_FINGERPRINT
        ]
        if not signals:
            raise FeatureExtractionError(
                ReasonCode.LINK_FINGERPRINT_UNAVAILABLE,
                "no link fingerprint in the causal window",
            )
        if len(signals) < MINIMUM_WINDOW_SAMPLES:
            raise FeatureExtractionError(
                ReasonCode.INSUFFICIENT_SAMPLES,
                f"at least {MINIMUM_WINDOW_SAMPLES} link snapshots are required",
            )

        node_ids = set(self._probe_node_ids)
        pooled = [signal for signal in signals if signal.receiver_id not in node_ids]

        link_features = _aggregate_optional([signal.link_rate_mbps for signal in pooled])
        rx_features = _aggregate_optional([signal.rx_rate_mbps for signal in pooled])
        tx_features = _aggregate_optional([signal.tx_rate_mbps for signal in pooled])
        rtt_features = _aggregate_optional([signal.rtt_ms for signal in pooled])
        jitter_features = _aggregate_optional([signal.rtt_jitter_ms for signal in pooled])
        loss_features = _aggregate_optional([signal.loss_ratio for signal in pooled])

        node_values: list[float | None] = []
        for node_id in self._probe_node_ids:
            node_signals = [signal for signal in signals if signal.receiver_id == node_id]
            node_values.extend(_aggregate_optional([signal.rtt_ms for signal in node_signals]))
            node_values.extend(_aggregate_optional([signal.rtt_jitter_ms for signal in node_signals]))
            node_values.extend(_aggregate_optional([signal.loss_ratio for signal in node_signals]))

        band_counts = Counter(signal.band for signal in pooled if signal.band is not None)
        selected_band: WifiBand | None = None
        if band_counts:
            band_order = (
                WifiBand.BAND_2_4_GHZ,
                WifiBand.BAND_5_GHZ,
                WifiBand.BAND_6_GHZ,
            )
            selected_band = max(
                band_order,
                key=lambda band: (band_counts[band], -band_order.index(band)),
            )

        values: tuple[float | None, ...] = (
            *link_features,
            *rx_features,
            *tx_features,
            *rtt_features,
            *jitter_features,
            *loss_features,
            float(selected_band is WifiBand.BAND_2_4_GHZ),
            float(selected_band is WifiBand.BAND_5_GHZ),
            float(selected_band is WifiBand.BAND_6_GHZ),
            float(selected_band is None),
            *node_values,
        )
        return FeatureVectorV1(
            device_id=device_id,
            method=self.method,
            window_start=window_start,
            window_end=window_end,
            feature_names=link_fingerprint_feature_names(len(self._probe_node_ids)),
            values=values,
            sample_count=len(signals),
        )

