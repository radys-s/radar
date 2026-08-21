from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable
from uuid import UUID

from .features import FeatureExtractionError, FeatureExtractor, LinkFingerprintFeatureExtractor
from .model import InMemoryModelStore, ModelStore
from .models import (
    LocationEstimateV1,
    LocationState,
    MeasurementV1,
    ReasonCode,
    require_utc,
)


class LocalizationEngine:
    def __init__(
        self,
        *,
        feature_extractor: FeatureExtractor | None = None,
        model_store: ModelStore | None = None,
        stale_after: timedelta = timedelta(seconds=30),
        window_duration: timedelta | None = None,
    ) -> None:
        if stale_after <= timedelta(0):
            raise ValueError("stale_after must be positive")
        if feature_extractor is not None and window_duration is not None:
            raise ValueError("pass window_duration only when building the default extractor")
        self._feature_extractor = feature_extractor or LinkFingerprintFeatureExtractor(
            **({"window_duration": window_duration} if window_duration is not None else {})
        )
        self._model_store = model_store or InMemoryModelStore()
        self._stale_after = stale_after

    def estimate(
        self,
        *,
        device_id: UUID,
        measurements: Iterable[MeasurementV1],
        evaluated_at: datetime,
    ) -> LocationEstimateV1:
        require_utc(evaluated_at, "evaluated_at")
        relevant = tuple(
            sorted(
                (
                    measurement
                    for measurement in measurements
                    if measurement.device_id == device_id
                    and measurement.observed_at <= evaluated_at
                ),
                key=lambda measurement: (measurement.observed_at, str(measurement.measurement_id)),
            )
        )
        if not relevant:
            return self._unavailable(
                device_id=device_id,
                evaluated_at=evaluated_at,
                state=LocationState.STALE,
                last_seen_at=None,
                reason_code=ReasonCode.NO_MEASUREMENTS,
            )

        last_seen_at = relevant[-1].observed_at
        if evaluated_at - last_seen_at > self._stale_after:
            return self._unavailable(
                device_id=device_id,
                evaluated_at=evaluated_at,
                state=LocationState.STALE,
                last_seen_at=last_seen_at,
                reason_code=ReasonCode.MEASUREMENT_STALE,
            )

        model = self._model_store.get(device_id)
        if (
            model is None
            or not model.is_calibrated
            or model.method != self._feature_extractor.method
        ):
            return self._unavailable(
                device_id=device_id,
                evaluated_at=evaluated_at,
                state=LocationState.UNKNOWN,
                last_seen_at=last_seen_at,
                reason_code=ReasonCode.MODEL_NOT_READY,
            )

        try:
            # The window ends at the freshest observation, not at evaluated_at: a
            # snapshot series stays usable while the device is still considered
            # fresh, instead of decaying the moment nobody pushes a new sample.
            vector = self._feature_extractor.extract(
                device_id=device_id,
                measurements=relevant,
                window_end=last_seen_at,
            )
        except FeatureExtractionError as error:
            return self._unavailable(
                device_id=device_id,
                evaluated_at=evaluated_at,
                state=LocationState.UNKNOWN,
                last_seen_at=last_seen_at,
                reason_code=error.reason_code,
            )

        prediction = model.predict(vector)
        return LocationEstimateV1(
            device_id=device_id,
            evaluated_at=evaluated_at,
            state=LocationState.LOCATED,
            zone_id=prediction.zone_id,
            confidence=prediction.confidence,
            last_seen_at=last_seen_at,
            reason_codes=prediction.reason_codes,
            alternatives=prediction.alternatives,
            method=model.method,
            model_version=model.model_version,
            sample_count=vector.sample_count,
        )

    @staticmethod
    def _unavailable(
        *,
        device_id: UUID,
        evaluated_at: datetime,
        state: LocationState,
        last_seen_at: datetime | None,
        reason_code: ReasonCode,
    ) -> LocationEstimateV1:
        return LocationEstimateV1(
            device_id=device_id,
            evaluated_at=evaluated_at,
            state=state,
            zone_id=None,
            confidence=None,
            last_seen_at=last_seen_at,
            reason_codes=(reason_code,),
        )

