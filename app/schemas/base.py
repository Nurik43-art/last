from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer, model_validator

class ORMResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class NonNullPatch(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def reject_null(cls, value):
        if isinstance(value, dict) and any(v is None for k, v in value.items() if k in cls.model_fields):
            raise ValueError("Update fields cannot be null; omit fields to leave them unchanged")
        return value


def strip_text(value):
    """Trim surrounding whitespace so '   ' cannot pass min_length checks."""
    if isinstance(value, str):
        return value.strip()
    return value


def _as_utc_iso(value: datetime) -> str:
    """SQLite returns naive UTC timestamps, PostgreSQL aware ones: always send ISO 8601 with a zone."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UtcDateTime = Annotated[datetime, PlainSerializer(_as_utc_iso, return_type=str)]
