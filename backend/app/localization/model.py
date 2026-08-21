from __future__ import annotations

from dataclasses import dataclass
import math
from statistics import median, pstdev
from typing import Protocol, Sequence
from uuid import UUID

from app.core.statistics import interquartile_range

from .features import FeatureVectorV1
from .models import LINK_FINGERPRINT_METHOD, ReasonCode, ZoneAlternativeV1


@dataclass(frozen=True, slots=True)
class LabeledFeatureVectorV1:
    zone_id: UUID
    vector: FeatureVectorV1


@dataclass(frozen=True, slots=True)
class ModelPredictionV1:
    zone_id: UUID
    confidence: float
    alternatives: tuple[ZoneAlternativeV1, ...]
    reason_codes: tuple[ReasonCode, ...] = ()


class LocationModel(Protocol):
    device_id: UUID
    method: str
    model_version: str
    is_calibrated: bool

    def predict(self, vector: FeatureVectorV1) -> ModelPredictionV1: ...


class ModelStore(Protocol):
    def get(self, device_id: UUID) -> LocationModel | None: ...

    def save(self, model: LocationModel) -> None: ...


class InMemoryModelStore:
    def __init__(self) -> None:
        self._models: dict[UUID, LocationModel] = {}

    def get(self, device_id: UUID) -> LocationModel | None:
        return self._models.get(device_id)

    def save(self, model: LocationModel) -> None:
        self._models[model.device_id] = model


def _robust_scale(values: Sequence[float]) -> float:
    scale = interquartile_range(values) / 1.349
    if scale > 1e-12:
        return scale
    fallback = pstdev(values)
    return fallback if fallback > 1e-12 else 1.0


@dataclass(frozen=True, slots=True)
class LinkFingerprintModel:
    device_id: UUID
    model_version: str
    feature_names: tuple[str, ...]
    imputations: tuple[float, ...]
    centers: tuple[float, ...]
    scales: tuple[float, ...]
    zone_centroids: tuple[tuple[UUID, tuple[float, ...]], ...]
    low_confidence_threshold: float = 0.65
    method: str = LINK_FINGERPRINT_METHOD
    is_calibrated: bool = True

    def __post_init__(self) -> None:
        width = len(self.feature_names)
        if width == 0:
            raise ValueError("a model requires at least one feature")
        if not (len(self.imputations) == len(self.centers) == len(self.scales) == width):
            raise ValueError("model normalization vectors have incompatible lengths")
        if len(self.zone_centroids) < 2:
            raise ValueError("at least two calibrated zones are required")
        if not 0.0 <= self.low_confidence_threshold <= 1.0:
            raise ValueError("low_confidence_threshold must be between 0 and 1")
        if any(scale <= 0.0 or not math.isfinite(scale) for scale in self.scales):
            raise ValueError("all feature scales must be finite and positive")
        if any(len(centroid) != width for _, centroid in self.zone_centroids):
            raise ValueError("zone centroids have incompatible lengths")

    @classmethod
    def calibrate(
        cls,
        *,
        device_id: UUID,
        samples: Sequence[LabeledFeatureVectorV1],
        model_version: str = "link_fingerprint_v1.0",
        low_confidence_threshold: float = 0.65,
    ) -> LinkFingerprintModel:
        if not samples:
            raise ValueError("calibration requires labeled feature vectors")
        if any(sample.vector.device_id != device_id for sample in samples):
            raise ValueError("all calibration vectors must belong to device_id")
        if any(sample.vector.method != LINK_FINGERPRINT_METHOD for sample in samples):
            raise ValueError("all calibration vectors must use link_fingerprint_v1")

        feature_names = samples[0].vector.feature_names
        if any(sample.vector.feature_names != feature_names for sample in samples):
            raise ValueError("all calibration vectors must share one feature schema")

        zones = sorted({sample.zone_id for sample in samples}, key=str)
        if len(zones) < 2:
            raise ValueError("calibration requires at least two zones")

        columns = list(zip(*(sample.vector.values for sample in samples), strict=True))
        imputations: list[float] = []
        for column in columns:
            present = [float(value) for value in column if value is not None]
            imputations.append(float(median(present)) if present else 0.0)

        filled_rows = [
            tuple(
                imputations[index] if value is None else float(value)
                for index, value in enumerate(sample.vector.values)
            )
            for sample in samples
        ]
        filled_columns = list(zip(*filled_rows, strict=True))
        centers = tuple(float(median(column)) for column in filled_columns)
        scales = tuple(_robust_scale(column) for column in filled_columns)
        standardized_rows = [
            tuple((value - centers[index]) / scales[index] for index, value in enumerate(row))
            for row in filled_rows
        ]

        zone_centroids: list[tuple[UUID, tuple[float, ...]]] = []
        for zone_id in zones:
            zone_rows = [
                standardized_rows[index]
                for index, sample in enumerate(samples)
                if sample.zone_id == zone_id
            ]
            zone_columns = zip(*zone_rows, strict=True)
            zone_centroids.append(
                (zone_id, tuple(float(median(column)) for column in zone_columns))
            )

        return cls(
            device_id=device_id,
            model_version=model_version,
            feature_names=feature_names,
            imputations=tuple(imputations),
            centers=centers,
            scales=scales,
            zone_centroids=tuple(zone_centroids),
            low_confidence_threshold=low_confidence_threshold,
        )

    def _standardize(self, vector: FeatureVectorV1) -> tuple[float, ...]:
        if vector.device_id != self.device_id:
            raise ValueError("feature vector belongs to another device")
        if vector.method != self.method or vector.feature_names != self.feature_names:
            raise ValueError("feature vector is incompatible with this model")
        return tuple(
            (
                (self.imputations[index] if value is None else value) - self.centers[index]
            )
            / self.scales[index]
            for index, value in enumerate(vector.values)
        )

    def predict(self, vector: FeatureVectorV1) -> ModelPredictionV1:
        standardized = self._standardize(vector)
        distances = sorted(
            (
                (
                    zone_id,
                    math.sqrt(
                        sum(
                            (value - centroid[index]) ** 2
                            for index, value in enumerate(standardized)
                        )
                        / len(standardized)
                    ),
                )
                for zone_id, centroid in self.zone_centroids
            ),
            key=lambda item: (item[1], str(item[0])),
        )
        best_zone_id, best_distance = distances[0]
        second_distance = distances[1][1]
        denominator = best_distance + second_distance
        confidence = 0.5 if denominator <= 1e-12 else second_distance / denominator
        confidence = min(1.0, max(0.0, confidence))
        reason_codes = (
            (ReasonCode.LOW_CONFIDENCE,)
            if confidence < self.low_confidence_threshold
            else ()
        )
        alternatives = tuple(
            ZoneAlternativeV1(
                zone_id=zone_id,
                score=1.0 / (1.0 + distance),
                distance=distance,
            )
            for zone_id, distance in distances[1:]
        )
        return ModelPredictionV1(
            zone_id=best_zone_id,
            confidence=confidence,
            alternatives=alternatives,
            reason_codes=reason_codes,
        )

