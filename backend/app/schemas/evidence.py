from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.datetime_utils import ensure_utc


class EvidenceResponse(BaseModel):
    """Serialized forensic evidence metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    original_filename: str
    stored_filename: str
    storage_path: str
    file_type: str
    mime_type: Optional[str]
    file_size: int
    sha256_hash: str
    processing_status: str
    is_duplicate_hash: bool = False
    duplicate_of_ids: list[UUID] = Field(default_factory=list)
    uploaded_at: datetime

    @field_validator("uploaded_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class EvidenceListResponse(BaseModel):
    """Inventory of evidence items associated with a case."""

    items: list[EvidenceResponse]
    total: int


class EvidenceFileUploadResult(BaseModel):
    """Per-file upload outcome returned from multi-file upload requests."""

    filename: str
    status: Literal["uploaded", "failed"]
    message: str
    error_code: Optional[str] = None
    duplicate_detected: bool = False
    matching_evidence_ids: list[UUID] = Field(default_factory=list)
    evidence: Optional[EvidenceResponse] = None


class EvidenceBatchUploadResponse(BaseModel):
    """Batch upload summary preserving per-file success and failure details."""

    case_id: UUID
    total_files: int
    uploaded_count: int
    failed_count: int
    results: list[EvidenceFileUploadResult]


class EvidenceIntegrityResponse(BaseModel):
    """Result of recalculating and verifying the stored file's SHA-256 digest."""

    evidence_id: UUID
    case_id: UUID
    original_filename: str
    recorded_sha256: str
    computed_sha256: Optional[str]
    file_exists: bool
    integrity_status: Literal["verified", "mismatch", "missing"]
    recorded_size: int
    actual_size: Optional[int]
    checked_at: datetime

    @field_validator("checked_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)
