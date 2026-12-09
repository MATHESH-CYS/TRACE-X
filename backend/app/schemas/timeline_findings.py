from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.utils.datetime_utils import ensure_utc

TimestampQuality = Literal[
    "EXACT_TZ",
    "AMBIGUOUS_NO_TIMEZONE",
    "AMBIGUOUS_FORMAT",
    "INVALID",
    "MISSING",
]
FindingSeverity = Literal["LOW", "MEDIUM", "HIGH"]


class AssociatedEntitySummary(BaseModel):
    """Lightweight entity summary attached to a timeline event."""

    entity_id: UUID
    entity_type: str
    normalized_value: str


class TimelineEventResponse(BaseModel):
    """Serialized forensic timeline event with explicit timestamp quality provenance."""

    event_id: UUID
    case_id: UUID
    analysis_run_id: UUID
    evidence_id: UUID
    record_id: UUID
    original_filename: str
    original_timestamp: Optional[str] = None
    normalized_timestamp: Optional[datetime] = None
    timezone_info: Optional[str] = None
    timestamp_quality: TimestampQuality
    event_type: str
    description: str
    associated_entity_ids: list[UUID] = Field(default_factory=list)
    associated_entities: list[AssociatedEntitySummary] = Field(default_factory=list)
    source_record_locator: str

    @field_validator("normalized_timestamp", mode="after")
    @classmethod
    def normalize_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return ensure_utc(value) if value is not None else None


class TimelineListResponse(BaseModel):
    """Timeline or event listing response with quality counts and pagination."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    items: list[TimelineEventResponse]
    uncomparable_items: list[TimelineEventResponse] = Field(default_factory=list)
    total: int
    comparable_count: int
    ambiguous_count: int
    missing_count: int
    invalid_count: int
    limit: int
    offset: int


class FindingRecordReference(BaseModel):
    """Source record reference supporting a detection finding."""

    evidence_id: UUID
    original_filename: str
    record_id: UUID
    record_locator: str
    original_timestamp: Optional[str] = None
    context: str


class DetectionRuleSchema(BaseModel):
    """Rule definition metadata exposed alongside findings."""

    rule_id: str
    rule_name: str
    description: str
    configurable_parameters: dict[str, Any] = Field(default_factory=dict)
    implementation_logic: str
    severity: FindingSeverity
    explanation_template: str
    required_evidence_fields: list[str] = Field(default_factory=list)


class RuleRiskContribution(BaseModel):
    """Single rule's non-duplicated contribution to the case prioritization score."""

    rule_id: str
    rule_name: str
    severity: FindingSeverity
    points: int
    finding_count: int


class CaseRiskScoreSummary(BaseModel):
    """Transparent 0-100 triage prioritization breakdown."""

    total_score: int
    max_possible_score: int = 100
    scoring_methodology: str
    contributions: list[RuleRiskContribution] = Field(default_factory=list)


class FindingResponse(BaseModel):
    """Serialized suspicious-pattern or correlation finding."""

    finding_id: UUID
    case_id: UUID
    analysis_run_id: UUID
    rule_id: str
    rule_name: Optional[str] = None
    title: str
    severity: FindingSeverity
    description: str
    observation: str
    interpretation: str
    risk_score: int
    review_status: str
    supporting_evidence_ids: list[UUID] = Field(default_factory=list)
    supporting_filenames: list[str] = Field(default_factory=list)
    supporting_record_references: list[FindingRecordReference] = Field(default_factory=list)
    timestamp: Optional[datetime] = None
    created_at: datetime

    @field_validator("timestamp", "created_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        return ensure_utc(value) if value is not None else None


class FindingDetailResponse(FindingResponse):
    """Detailed finding payload including rule definition metadata."""

    rule: Optional[DetectionRuleSchema] = None


class FindingListResponse(BaseModel):
    """Paginated findings response with transparent case risk score breakdown."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    items: list[FindingResponse]
    total: int
    limit: int
    offset: int
    severity_counts: dict[str, int] = Field(default_factory=dict)
    risk_score_summary: CaseRiskScoreSummary
    rules_catalog: list[DetectionRuleSchema] = Field(default_factory=list)
