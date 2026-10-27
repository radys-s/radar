from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from statistics import median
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


# Same floor as `app.probe.wifi.NO_SIGNAL_DBM`; the localization core does not
# import from the probe package.
NO_SIGNAL_DBM: Final = -100.0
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


def link_fingerprint_feature_names(
    probe_node_count: int = 0, wifi_bssids: Sequence[str] = ()
) -> tuple[str, ...]:
    """Feature schema for a given number of extra probe nodes and heard access points.

    Without either this is exactly the base schema, so models and calibrations
    made before they existed stay valid.
    """
    return (
        LINK_FINGERPRINT_FEATURE_NAMES
        + tuple(
            f"node{index}_{suffix}"
            for index in range(1, probe_node_count + 1)
            for suffix in _NODE_FEATURE_SUFFIXES
        )
        + tuple(f"wifi_{bssid.replace(':', '')}_dbm" for bssid in wifi_bssids)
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

    `wifi_bssids` is the fixed, ordered list of access points the device itself
    hears. Each becomes one dBm column (median over the window); an access point
    not heard in the window reads `NO_SIGNAL_DBM`, never None, so "out of range"
    stays an ordered value a distance metric can use.
    """

    method = LINK_FINGERPRINT_METHOD

    def __init__(
        self,
        *,
        window_duration: timedelta = WINDOW_DURATION,
        probe_node_ids: Sequence[str] = (),
        wifi_bssids: Sequence[str] = (),
    ) -> None:
        if window_duration <= timedelta(0):
            raise ValueError("window_duration must be positive")
        self._window_duration = window_duration
        self._probe_node_ids = tuple(probe_node_ids)
        if len(set(self._probe_node_ids)) != len(self._probe_node_ids):
            raise ValueError("probe_node_ids must be unique")
        self._wifi_bssids = tuple(wifi_bssids)
        if len(set(self._wifi_bssids)) != len(self._wifi_bssids):
            raise ValueError("wifi_bssids must be unique")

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

        wifi_values: list[float | None] = []
        wifi_maps = [dict(signal.wifi) for signal in pooled if signal.wifi]
        for bssid in self._wifi_bssids:
            heard = [heard_map[bssid] for heard_map in wifi_maps if bssid in heard_map]
            wifi_values.append(float(median(heard)) if heard else NO_SIGNAL_DBM)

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
            *wifi_values,
        )
        return FeatureVectorV1(
            device_id=device_id,
            method=self.method,
            window_start=window_start,
            window_end=window_end,
            feature_names=link_fingerprint_feature_names(
                len(self._probe_node_ids), self._wifi_bssids
            ),
            values=values,
            sample_count=len(signals),
        )

