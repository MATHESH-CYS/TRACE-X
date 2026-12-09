from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.analysis import EntityType
from app.utils.datetime_utils import ensure_utc


class SourceRecordReference(BaseModel):
    """Traceable reference to a specific parsed evidence record supporting a correlation."""

    occurrence_id: UUID
    evidence_id: UUID
    original_filename: str
    record_id: UUID
    record_locator: str
    original_value: str
    observed_timestamp: Optional[datetime] = None
    context: str

    @field_validator("observed_timestamp", mode="after")
    @classmethod
    def normalize_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return ensure_utc(value) if value is not None else None


class CorrelationResponse(BaseModel):
    """Explainable cross-source correlation relationship for an entity."""

    relationship_id: UUID
    case_id: UUID
    analysis_run_id: UUID
    source_entity_id: UUID
    target_entity_id: Optional[UUID] = None
    entity_type: EntityType
    normalized_value: str
    original_values: list[str] = Field(default_factory=list)
    relationship_type: str
    rule_id: str
    explanation: str
    source_file_count: int
    occurrence_count: int
    supporting_occurrence_ids: list[UUID] = Field(default_factory=list)
    supporting_evidence_ids: list[UUID] = Field(default_factory=list)
    supporting_filenames: list[str] = Field(default_factory=list)
    source_record_references: list[SourceRecordReference] = Field(default_factory=list)
    created_at: datetime

    @field_validator("created_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class CorrelationListResponse(BaseModel):
    """Collection of cross-source correlations for a case."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    items: list[CorrelationResponse]
    total: int


class CorrelationRuleSummary(BaseModel):
    """Rule metadata returned in correlation summary."""

    id: str
    name: str
    description: str
    relationship_type: str


class CorrelationSummaryResponse(BaseModel):
    """Aggregated correlation metrics for an investigation case."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    total_correlated_entities: int
    total_relationships: int
    total_entity_evidence_links: int
    total_supporting_occurrences: int
    distinct_source_files_involved: int
    by_entity_type: dict[str, int] = Field(default_factory=dict)
    rules_applied: list[CorrelationRuleSummary] = Field(default_factory=list)


class EntityEvidenceLinkResponse(BaseModel):
    """Entity-to-evidence link used for traceability and relationship graph edges."""

    relationship_id: UUID
    entity_id: UUID
    evidence_id: UUID
    original_filename: str
    occurrence_count: int
    explanation: str
    supporting_occurrence_ids: list[UUID] = Field(default_factory=list)
    source_record_references: list[SourceRecordReference] = Field(default_factory=list)


class CoOccurringEntityResponse(BaseModel):
    """Another entity in the same case appearing in at least one shared evidence file."""

    entity_id: UUID
    entity_type: EntityType
    normalized_value: str
    original_value: str
    shared_evidence_ids: list[UUID] = Field(default_factory=list)
    shared_filenames: list[str] = Field(default_factory=list)
    relationship_type: str
    explanation: str


class RelatedEntitiesResponse(BaseModel):
    """Correlation, evidence links, and co-occurring entities for a single entity."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    entity_id: UUID
    entity_type: EntityType
    normalized_value: str
    original_value: str
    cross_source_correlation: Optional[CorrelationResponse] = None
    evidence_links: list[EntityEvidenceLinkResponse] = Field(default_factory=list)
    related_entities: list[CoOccurringEntityResponse] = Field(default_factory=list)
