from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.datetime_utils import ensure_utc

CaseStatus = Literal["open", "active", "in_review", "closed", "archived"]
CasePriority = Literal["low", "medium", "high", "critical"]


class CaseCreate(BaseModel):
    """Payload for creating a new forensic investigation case."""

    title: str = Field(..., min_length=3, max_length=200)
    case_number: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = Field(default=None, max_length=4000)
    status: CaseStatus = "open"
    priority: CasePriority = "medium"
    lead_investigator: Optional[str] = Field(default=None, max_length=120)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Title must contain at least 3 non-whitespace characters.")
        return cleaned

    @field_validator("case_number", "description", "lead_investigator", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @field_validator("case_number")
    @classmethod
    def validate_case_number(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and len(value) < 2:
            raise ValueError("Case number must be at least 2 characters when provided.")
        return value


class CaseResponse(BaseModel):
    """Serialized case returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_number: str
    title: str
    description: Optional[str]
    status: CaseStatus
    priority: CasePriority
    lead_investigator: Optional[str]
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class CaseListResponse(BaseModel):
    """Paginated/summarized list of cases."""

    items: list[CaseResponse]
    total: int
