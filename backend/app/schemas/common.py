from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_serializer, field_validator

from app.core.time import ensure_utc

SCHEMA_VERSION = "1.0"
SchemaVersion = Literal["1.0"]


def normalize_mac(value: str) -> str:
    compact = re.sub(r"[:.\-\s]", "", value)
    if len(compact) != 12 or not re.fullmatch(r"[0-9A-Fa-f]{12}", compact):
        raise ValueError("MAC address must contain exactly 12 hexadecimal digits")
    return ":".join(compact[index : index + 2] for index in range(0, 12, 2)).lower()


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    @field_serializer("*", when_used="json", check_fields=False)
    def serialize_values(self, value: object) -> object:
        if isinstance(value, datetime):
            return ensure_utc(value).isoformat().replace("+00:00", "Z")
        return value


class ErrorResponse(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    detail: str
