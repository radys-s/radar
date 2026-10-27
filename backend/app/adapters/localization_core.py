from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from app.core.time import ensure_utc
from app.localization import (
    CalibrationWindowV1,
    FeatureExtractionError,
    InMemoryModelStore,
    LinkFingerprintCalibrator,
    LinkFingerprintFeatureExtractor,
    LocalizationEngine,
    LocationState,
    MeasurementV1,
    ReasonCode,
    SignalV1,
    WifiBand,
)
from app.ports.localization import (
    CalibrationWindow,
    EngineEstimate,
    FingerprintMeasurement,
    ZoneScore,
)


class LinkFingerprintLocalizationAdapter:
    """Maps persisted observations to the pure localization domain core."""

    def __init__(self, *, stale_after_seconds: int, window_seconds: int) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self._stale_after = timedelta(seconds=stale_after_seconds)
        self._window_duration = timedelta(seconds=window_seconds)

    async def estimate(
        self,
        *,
        device_id: str,
        current_measurements: tuple[FingerprintMeasurement, ...],
        calibration_windows: tuple[CalibrationWindow, ...],
        evaluated_at,
    ) -> EngineEstimate:
        # One extractor for calibration and inference: a fingerprint model is only
        # meaningful when both sides derive features over the same window and the
        # same node list. The list is every probe node seen on either side, sorted,
        # so a node that is silent right now keeps its (missing) columns.
        node_ids = sorted(
            {
                item.source_id
                for item in (
                    *current_measurements,
                    *(m for window in calibration_windows for m in window.measurements),
                )
                if item.probe_node
            }
        )
        # Same idea for access points the device itself hears: the column set is
        # every BSSID seen on either side, so one that is out of range right now
        # keeps its column (at the no-signal floor).
        wifi_bssids = sorted(
            {
                bssid
                for item in (
                    *current_measurements,
                    *(m for window in calibration_windows for m in window.measurements),
                )
                for bssid in (item.fingerprint.wifi or {})
            }
        )
        extractor = LinkFingerprintFeatureExtractor(
            window_duration=self._window_duration,
            probe_node_ids=node_ids,
            wifi_bssids=wifi_bssids,
        )
        model_store = InMemoryModelStore()
        core_windows = tuple(self._calibration_window(window, UUID(device_id)) for window in calibration_windows)
        try:
            LinkFingerprintCalibrator(
                feature_extractor=extractor
            ).calibrate_and_save(
                device_id=UUID(device_id),
                windows=core_windows,
                model_store=model_store,
            )
        except FeatureExtractionError as error:
            return self._unknown(error.reason_code.value)
        except ValueError:
            return self._unknown(ReasonCode.MODEL_NOT_READY.value)

        result = LocalizationEngine(
            feature_extractor=extractor,
            model_store=model_store,
            stale_after=self._stale_after,
        ).estimate(
            device_id=UUID(device_id),
            measurements=tuple(
                self._measurement(measurement, UUID(device_id))
                for measurement in current_measurements
            ),
            evaluated_at=ensure_utc(evaluated_at),
        )
        return EngineEstimate(
            state=result.state.value,
            zone_id=str(result.zone_id) if result.zone_id else None,
            confidence=result.confidence,
            alternatives=tuple(
                ZoneScore(zone_id=str(alternative.zone_id), score=alternative.score)
                for alternative in result.alternatives
            ),
            reason_codes=tuple(code.value for code in result.reason_codes),
            method=result.method,
        )

    @classmethod
    def _calibration_window(
        cls,
        window: CalibrationWindow,
        device_id: UUID,
    ) -> CalibrationWindowV1:
        return CalibrationWindowV1(
            zone_id=UUID(window.zone_id),
            window_end=ensure_utc(window.window_end),
            measurements=tuple(cls._measurement(item, device_id) for item in window.measurements),
        )

    @staticmethod
    def _measurement(item: FingerprintMeasurement, device_id: UUID) -> MeasurementV1:
        fingerprint = item.fingerprint
        band = LinkFingerprintLocalizationAdapter._band(fingerprint.band)
        has_signal = band is not None or any(
            value is not None
            for value in (
                fingerprint.link_rate_mbps,
                fingerprint.rx_rate_mbps,
                fingerprint.tx_rate_mbps,
                fingerprint.rtt_ms,
                fingerprint.rtt_jitter_ms,
                fingerprint.loss_ratio,
            )
        ) or bool(fingerprint.wifi)
        signals = (
            (
                SignalV1.link_fingerprint(
                    receiver_id=item.source_id,
                    band=band,
                    link_rate_mbps=fingerprint.link_rate_mbps,
                    rx_rate_mbps=fingerprint.rx_rate_mbps,
                    tx_rate_mbps=fingerprint.tx_rate_mbps,
                    rtt_ms=fingerprint.rtt_ms,
                    rtt_jitter_ms=fingerprint.rtt_jitter_ms,
                    loss_ratio=fingerprint.loss_ratio,
                    wifi=fingerprint.wifi,
                ),
            )
            if has_signal
            else ()
        )
        return MeasurementV1(
            measurement_id=UUID(item.measurement_id),
            device_id=device_id,
            source_id=item.source_id,
            observed_at=ensure_utc(item.observed_at),
            signals=signals,
        )

    @staticmethod
    def _band(value: str | None) -> WifiBand | None:
        if value is None:
            return None
        normalized = (
            value.strip()
            .lower()
            .replace(" ", "")
            .replace("_", "")
            .replace("-", "")
            .replace(".", "")
            .removesuffix("hz")
            .removesuffix("g")
        )
        aliases = {
            "24": WifiBand.BAND_2_4_GHZ,
            "5": WifiBand.BAND_5_GHZ,
            "50": WifiBand.BAND_5_GHZ,
            "6": WifiBand.BAND_6_GHZ,
        }
        return aliases.get(normalized)

    @staticmethod
    def _unknown(reason_code: str) -> EngineEstimate:
        return EngineEstimate(
            state=LocationState.UNKNOWN.value,
            zone_id=None,
            confidence=None,
            alternatives=(),
            reason_codes=(reason_code,),
            method=None,
        )

