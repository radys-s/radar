from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
import math
from collections.abc import Mapping
from numbers import Real
from typing import Final, Literal
from uuid import UUID


SCHEMA_VERSION_V1: Final = "1.0"
LINK_FINGERPRINT_METHOD: Final = "link_fingerprint_v1"


class LocationState(StrEnum):
    LOCATED = "located"
    UNKNOWN = "unknown"
    STALE = "stale"


class ReasonCode(StrEnum):
    RSSI_UNAVAILABLE = "RSSI_UNAVAILABLE"
    LINK_FINGERPRINT_UNAVAILABLE = "LINK_FINGERPRINT_UNAVAILABLE"
    INSUFFICIENT_SAMPLES = "INSUFFICIENT_SAMPLES"
    MODEL_NOT_READY = "MODEL_NOT_READY"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    UNCALIBRATED = "UNCALIBRATED"
    DEVICE_OFFLINE = "DEVICE_OFFLINE"
    OUT_OF_DISTRIBUTION = "OUT_OF_DISTRIBUTION"
    NO_MEASUREMENTS = "NO_MEASUREMENTS"
    MEASUREMENT_STALE = "MEASUREMENT_STALE"
    THIN_CALIBRATION = "THIN_CALIBRATION"


class SignalKind(StrEnum):
    RSSI = "rssi"
    LINK_FINGERPRINT = "link_fingerprint"


class WifiBand(StrEnum):
    BAND_2_4_GHZ = "2.4_ghz"
    BAND_5_GHZ = "5_ghz"
    BAND_6_GHZ = "6_ghz"


def require_utc(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must be an aware UTC datetime")


def _validated_optional_rate(value: float | None, field_name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{field_name} must be a real number or None")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{field_name} must be finite and non-negative")
    return value


@dataclass(frozen=True, slots=True)
class SignalV1:
    """Versioned localization signal without client identity or traffic volume."""

    kind: SignalKind
    receiver_id: str
    rssi_dbm: float | None = None
    band: WifiBand | None = None
    link_rate_mbps: float | None = None
    rx_rate_mbps: float | None = None
    tx_rate_mbps: float | None = None
    rtt_ms: float | None = None
    rtt_jitter_ms: float | None = None
    loss_ratio: float | None = None
    # (bssid, dBm) pairs the device itself heard; empty when not measured.
    wifi: tuple[tuple[str, float], ...] = ()
    schema_version: Literal["1.0"] = field(default=SCHEMA_VERSION_V1, init=False)

    def __post_init__(self) -> None:
        if not self.receiver_id.strip():
            raise ValueError("receiver_id must not be empty")

        wifi = tuple(sorted((str(bssid), float(dbm)) for bssid, dbm in dict(self.wifi).items()))
        for bssid, dbm in wifi:
            if not bssid or not math.isfinite(dbm) or not -110.0 <= dbm <= -10.0:
                raise ValueError("wifi readings must be BSSID -> dBm between -110 and -10")
        object.__setattr__(self, "wifi", wifi)

        try:
            kind = SignalKind(self.kind)
        except ValueError as error:
            raise ValueError(f"unsupported signal kind: {self.kind!r}") from error
        object.__setattr__(self, "kind", kind)

        if self.band is not None:
            object.__setattr__(self, "band", WifiBand(self.band))

        object.__setattr__(
            self,
            "link_rate_mbps",
            _validated_optional_rate(self.link_rate_mbps, "link_rate_mbps"),
        )
        object.__setattr__(
            self,
            "rx_rate_mbps",
            _validated_optional_rate(self.rx_rate_mbps, "rx_rate_mbps"),
        )
        object.__setattr__(
            self,
            "tx_rate_mbps",
            _validated_optional_rate(self.tx_rate_mbps, "tx_rate_mbps"),
        )
        object.__setattr__(
            self, "rtt_ms", _validated_optional_rate(self.rtt_ms, "rtt_ms")
        )
        object.__setattr__(
            self,
            "rtt_jitter_ms",
            _validated_optional_rate(self.rtt_jitter_ms, "rtt_jitter_ms"),
        )
        if self.loss_ratio is not None:
            loss_ratio = _validated_optional_rate(self.loss_ratio, "loss_ratio")
            if loss_ratio is not None and loss_ratio > 1.0:
                raise ValueError("loss_ratio must be between 0 and 1")
            object.__setattr__(self, "loss_ratio", loss_ratio)

        if kind is SignalKind.RSSI:
            if isinstance(self.rssi_dbm, bool) or not isinstance(self.rssi_dbm, Real):
                raise TypeError("rssi_dbm must be a real number for an RSSI signal")
            rssi_dbm = float(self.rssi_dbm)
            if not math.isfinite(rssi_dbm) or not -110.0 <= rssi_dbm <= -10.0:
                raise ValueError("rssi_dbm must be between -110 and -10 dBm")
            object.__setattr__(self, "rssi_dbm", rssi_dbm)
            if any(
                value is not None
                for value in (
                    self.band,
                    self.link_rate_mbps,
                    self.rx_rate_mbps,
                    self.tx_rate_mbps,
                    self.rtt_ms,
                    self.rtt_jitter_ms,
                    self.loss_ratio,
                )
            ) or self.wifi:
                raise ValueError("RSSI signals cannot contain link fingerprint fields")
            return

        if self.rssi_dbm is not None:
            raise ValueError("link fingerprint signals cannot contain rssi_dbm")
        if all(
            value is None
            for value in (
                self.band,
                self.link_rate_mbps,
                self.rx_rate_mbps,
                self.tx_rate_mbps,
                self.rtt_ms,
                self.rtt_jitter_ms,
                self.loss_ratio,
            )
        ) and not self.wifi:
            raise ValueError("an unavailable signal must be represented by an empty signals tuple")

    @classmethod
    def rssi(cls, *, receiver_id: str, rssi_dbm: float) -> SignalV1:
        return cls(
            kind=SignalKind.RSSI,
            receiver_id=receiver_id,
            rssi_dbm=rssi_dbm,
        )

    @classmethod
    def link_fingerprint(
        cls,
        *,
        receiver_id: str,
        band: WifiBand | None,
        link_rate_mbps: float | None,
        rx_rate_mbps: float | None,
        tx_rate_mbps: float | None,
        rtt_ms: float | None = None,
        rtt_jitter_ms: float | None = None,
        loss_ratio: float | None = None,
        wifi: Mapping[str, float] | None = None,
    ) -> SignalV1:
        return cls(
            kind=SignalKind.LINK_FINGERPRINT,
            receiver_id=receiver_id,
            band=band,
            link_rate_mbps=link_rate_mbps,
            rx_rate_mbps=rx_rate_mbps,
            tx_rate_mbps=tx_rate_mbps,
            rtt_ms=rtt_ms,
            rtt_jitter_ms=rtt_jitter_ms,
            loss_ratio=loss_ratio,
            wifi=tuple((wifi or {}).items()),
        )


@dataclass(frozen=True, slots=True)
class MeasurementV1:
    measurement_id: UUID
    device_id: UUID
    source_id: str
    observed_at: datetime
    signals: tuple[SignalV1, ...] = ()
    schema_version: Literal["1.0"] = field(default=SCHEMA_VERSION_V1, init=False)

    def __post_init__(self) -> None:
        if not self.source_id.strip():
            raise ValueError("source_id must not be empty")
        require_utc(self.observed_at, "observed_at")
        object.__setattr__(self, "signals", tuple(self.signals))
        if not all(isinstance(signal, SignalV1) for signal in self.signals):
            raise TypeError("signals must contain only SignalV1 values")


@dataclass(frozen=True, slots=True)
class ZoneAlternativeV1:
    zone_id: UUID
    score: float
    distance: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.score) or not 0.0 <= self.score <= 1.0:
            raise ValueError("alternative score must be between 0 and 1")
        if not math.isfinite(self.distance) or self.distance < 0.0:
            raise ValueError("alternative distance must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class LocationEstimateV1:
    device_id: UUID
    evaluated_at: datetime
    state: LocationState
    zone_id: UUID | None
    confidence: float | None
    last_seen_at: datetime | None
    reason_codes: tuple[ReasonCode, ...] = ()
    alternatives: tuple[ZoneAlternativeV1, ...] = ()
    method: str | None = None
    model_version: str | None = None
    sample_count: int = 0
    schema_version: Literal["1.0"] = field(default=SCHEMA_VERSION_V1, init=False)

    def __post_init__(self) -> None:
        require_utc(self.evaluated_at, "evaluated_at")
        if self.last_seen_at is not None:
            require_utc(self.last_seen_at, "last_seen_at")
        object.__setattr__(self, "state", LocationState(self.state))
        object.__setattr__(
            self,
            "reason_codes",
            tuple(ReasonCode(code) for code in self.reason_codes),
        )
        object.__setattr__(self, "alternatives", tuple(self.alternatives))

        if self.sample_count < 0:
            raise ValueError("sample_count must be non-negative")

        if self.state is LocationState.LOCATED:
            if self.zone_id is None or self.confidence is None:
                raise ValueError("located estimates require zone_id and confidence")
            if not math.isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
                raise ValueError("confidence must be between 0 and 1")
            if not self.method:
                raise ValueError("located estimates require a method")
            return

        if self.zone_id is not None or self.confidence is not None:
            raise ValueError("unknown and stale estimates cannot expose zone or confidence")
        if self.alternatives:
            raise ValueError("unknown and stale estimates cannot expose alternatives")

