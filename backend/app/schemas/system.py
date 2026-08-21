from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion


class HealthResponse(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    status: Literal["ok"] = "ok"
    timestamp: datetime


class CapabilitiesResponse(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    source_kind: Literal["router_ui_visible"] = "router_ui_visible"
    observed_fields: list[str]
    rssi_available: Literal[False] = False
    localization_method: Literal["link_fingerprint_v1"] = "link_fingerprint_v1"
    localization_features: list[str]
    excluded_localization_fields: list[str]
    requires_calibration: Literal[True] = True
    minimum_zones: Literal[2] = 2
    minimum_samples_per_zone: Literal[4] = 4
    calibration_window_seconds: Literal[30] = 30
