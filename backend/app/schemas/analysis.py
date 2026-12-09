from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.datetime_utils import ensure_utc

EntityType = Literal["EMAIL", "PHONE", "IP", "URL", "TRANSACTION_ID"]


class UnifiedEvidenceRecordSchema(BaseModel):
    """Schema representing one normalized parser output record."""

    model_config = ConfigDict(from_attributes=True)

    record_id: UUID
    analysis_run_id: UUID
    case_id: UUID
    evidence_id: UUID
    original_filename: str
    record_locator: str
    content: str
    parsed_fields: dict[str, Any] = Field(default_factory=dict)
    observed_timestamp: Optional[datetime] = None
    parser_type: str
    parsing_status: str

    @field_validator("observed_timestamp", mode="after")
    @classmethod
    def normalize_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return ensure_utc(value) if value is not None else None


class EvidenceRecordsListResponse(BaseModel):
    """Collection of Unified Evidence Records for an evidence file."""

    evidence_id: UUID
    analysis_run_id: Optional[UUID] = None
    items: list[UnifiedEvidenceRecordSchema]
    total: int


class AnalysisFileStatus(BaseModel):
    """Per-file parsing and extraction outcome within an analysis run."""

    evidence_id: UUID
    original_filename: str
    file_type: str
    status: Literal["processed", "skipped", "failed"]
    records_created: int = 0
    occurrences_created: int = 0
    error_message: Optional[str] = None


class AnalysisRunResponse(BaseModel):
    """Serialized summary of a case analysis pipeline run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    status: str
    total_files: int
    processed_files: int
    skipped_files: int
    failed_files: int
    records_created: int
    entities_extracted: int
    occurrences_created: int
    file_results: list[AnalysisFileStatus] = Field(default_factory=list)
    error_message: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None

    @field_validator("started_at", "completed_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return ensure_utc(value) if value is not None else None


class AnalysisRunListResponse(BaseModel):
    """List of analysis runs executed for a case."""

    items: list[AnalysisRunResponse]
    total: int


class EntityOccurrenceResponse(BaseModel):
    """Provenance record for a single appearance of an entity."""

    id: UUID
    analysis_run_id: UUID
    entity_id: UUID
    case_id: UUID
    evidence_id: UUID
    original_filename: str
    record_id: UUID
    record_locator: str
    entity_type: EntityType
    original_value: str
    normalized_value: str
    context: str
    observed_timestamp: Optional[datetime] = None
    extraction_method: str

    @field_validator("observed_timestamp", mode="after")
    @classmethod
    def normalize_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return ensure_utc(value) if value is not None else None


class EntityResponse(BaseModel):
    """Unique case-scoped entity with aggregated occurrence provenance."""

    id: UUID
    case_id: UUID
    entity_type: EntityType
    original_value: str
    normalized_value: str
    occurrence_count: int
    source_filenames: list[str] = Field(default_factory=list)
    first_seen_at: datetime
    last_seen_at: datetime
    occurrences: list[EntityOccurrenceResponse] = Field(default_factory=list)

    @field_validator("first_seen_at", "last_seen_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class EntityListResponse(BaseModel):
    """Extracted entities for a case."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    items: list[EntityResponse]
    total: int
