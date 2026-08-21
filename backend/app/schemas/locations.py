from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion

LocationState = Literal["located", "unknown", "stale"]


class ZoneReference(ApiModel):
    id: UUID
    name: str


class LocationAlternative(ApiModel):
    zone: ZoneReference
    score: float = Field(ge=0, le=1)


class LocationEstimate(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    device_id: UUID
    state: LocationState
    zone: ZoneReference | None
    confidence: float | None = Field(default=None, ge=0, le=1)
    alternatives: list[LocationAlternative]
    method: Literal["link_fingerprint_v1"] | None
    last_seen_at: datetime
    reason_codes: list[str]
    # Relative to this device's own history, never metres. Null when the
    # history is too short or too flat to place the current reading.
    proximity: int | None = Field(default=None, ge=0, le=100)
    proximity_basis: Literal["link_rate", "rtt", "link_rate+rtt"] | None = None

    @model_validator(mode="after")
    def validate_state_contract(self) -> LocationEstimate:
        if self.state == "located":
            if self.zone is None or self.confidence is None or self.method is None:
                raise ValueError("located estimate requires zone, confidence and method")
        elif self.confidence is not None:
            raise ValueError("confidence must be null unless state is located")
        return self

