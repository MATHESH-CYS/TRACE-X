from datetime import datetime
from typing import Any

from pydantic import BaseModel, field_validator

from app.utils.datetime_utils import ensure_utc


class ErrorDetail(BaseModel):
    """Structured error payload returned by centralized exception handlers."""

    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    """Top-level error envelope."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Service and database readiness response."""

    status: str
    service: str
    version: str
    database: str
    timestamp: datetime

    @field_validator("timestamp", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)
