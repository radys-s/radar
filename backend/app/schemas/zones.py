from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion


class ZoneCreate(ApiModel):
    schema_version: SchemaVersion
    name: str = Field(min_length=1, max_length=120)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def fit_inside_floorplan(self) -> ZoneCreate:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("name cannot be blank")
        if self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("zone rectangle must fit inside normalized floorplan bounds")
        return self


class ZoneRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    id: UUID
    name: str
    x: float
    y: float
    width: float
    height: float
    created_at: datetime

