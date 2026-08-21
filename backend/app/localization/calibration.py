from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence
from uuid import UUID

from .features import LinkFingerprintFeatureExtractor
from .model import LabeledFeatureVectorV1, LinkFingerprintModel, ModelStore
from .models import MeasurementV1, require_utc


@dataclass(frozen=True, slots=True)
class CalibrationWindowV1:
    zone_id: UUID
    window_end: datetime
    measurements: tuple[MeasurementV1, ...]

    def __post_init__(self) -> None:
        require_utc(self.window_end, "window_end")
        object.__setattr__(self, "measurements", tuple(self.measurements))


class LinkFingerprintCalibrator:
    def __init__(self, *, feature_extractor: LinkFingerprintFeatureExtractor | None = None) -> None:
        self._feature_extractor = feature_extractor or LinkFingerprintFeatureExtractor()

    def calibrate(
        self,
        *,
        device_id: UUID,
        windows: Sequence[CalibrationWindowV1],
        model_version: str = "link_fingerprint_v1.0",
        low_confidence_threshold: float = 0.65,
    ) -> LinkFingerprintModel:
        if not windows:
            raise ValueError("calibration requires real labeled windows")
        samples = tuple(
            LabeledFeatureVectorV1(
                zone_id=window.zone_id,
                vector=self._feature_extractor.extract(
                    device_id=device_id,
                    measurements=window.measurements,
                    window_end=window.window_end,
                ),
            )
            for window in windows
        )
        return LinkFingerprintModel.calibrate(
            device_id=device_id,
            samples=samples,
            model_version=model_version,
            low_confidence_threshold=low_confidence_threshold,
        )

    def calibrate_and_save(
        self,
        *,
        device_id: UUID,
        windows: Sequence[CalibrationWindowV1],
        model_store: ModelStore,
        model_version: str = "link_fingerprint_v1.0",
        low_confidence_threshold: float = 0.65,
    ) -> LinkFingerprintModel:
        model = self.calibrate(
            device_id=device_id,
            windows=windows,
            model_version=model_version,
            low_confidence_threshold=low_confidence_threshold,
        )
        model_store.save(model)
        return model

