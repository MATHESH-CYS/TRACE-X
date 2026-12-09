from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.analysis import AnalysisRunResponse, EntityResponse
from app.schemas.case import CaseResponse
from app.schemas.correlation import CorrelationResponse
from app.schemas.evidence import EvidenceResponse
from app.schemas.timeline_findings import (
    CaseRiskScoreSummary,
    DetectionRuleSchema,
    FindingResponse,
    TimelineEventResponse,
)
from app.utils.datetime_utils import ensure_utc

GraphNodeType = Literal[
    "EVIDENCE_FILE",
    "EMAIL",
    "PHONE",
    "IP",
    "URL",
    "TRANSACTION_ID",
]
GraphEdgeType = Literal[
    "APPEARS_IN",
    "REFERENCED_IN",
    "SHARES_ENTITY",
    "ASSOCIATED_THROUGH_RECORD",
]


class GraphReferenceSchema(BaseModel):
    """Supporting evidence/record provenance attached to a graph node or edge."""

    evidence_id: UUID
    original_filename: str
    record_id: Optional[UUID] = None
    record_locator: Optional[str] = None
    context: Optional[str] = None


class GraphPositionSchema(BaseModel):
    """2D layout coordinates computed by NetworkX for React Flow."""

    x: float
    y: float


class GraphNodeSchema(BaseModel):
    """Graph node representing an evidence file or extracted normalized entity."""

    id: str
    node_type: GraphNodeType
    display_label: str
    entity_id: Optional[UUID] = None
    evidence_id: Optional[UUID] = None
    degree: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    position: GraphPositionSchema
    supporting_references: list[GraphReferenceSchema] = Field(default_factory=list)


class GraphEdgeSchema(BaseModel):
    """Traceable graph edge backed by persisted occurrence/correlation records."""

    id: str
    source: str
    target: str
    edge_type: GraphEdgeType
    explanation: str
    weight: int = 1
    supporting_evidence_ids: list[UUID] = Field(default_factory=list)
    supporting_references: list[GraphReferenceSchema] = Field(default_factory=list)


class GraphResponse(BaseModel):
    """Case-scoped NetworkX relationship graph ready for React Flow rendering."""

    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    nodes: list[GraphNodeSchema] = Field(default_factory=list)
    edges: list[GraphEdgeSchema] = Field(default_factory=list)
    node_type_counts: dict[str, int] = Field(default_factory=dict)
    edge_type_counts: dict[str, int] = Field(default_factory=dict)
    total_available_nodes: int = 0
    total_available_edges: int = 0
    truncated: bool = False


class ReportGenerateRequest(BaseModel):
    """Optional parameters supplied when generating a PDF investigation report."""

    analyst_notes: Optional[str] = Field(default=None, max_length=8000)
    analysis_run_id: Optional[UUID] = None


class ReportGraphSummary(BaseModel):
    """Compact graph summary embedded inside report preview and PDF."""

    node_count: int
    edge_count: int
    node_type_counts: dict[str, int] = Field(default_factory=dict)
    edge_type_counts: dict[str, int] = Field(default_factory=dict)
    top_connected_nodes: list[dict[str, Any]] = Field(default_factory=list)


class ReportPreviewResponse(BaseModel):
    """Full structured investigation report payload distinguishing observations vs findings."""

    report_title: str
    report_version: str
    generated_at: datetime
    case: CaseResponse
    investigator_display: str
    analysis_run_id: Optional[UUID] = None
    analysis_run: Optional[AnalysisRunResponse] = None
    evidence_inventory: list[EvidenceResponse] = Field(default_factory=list)
    extracted_entities: list[EntityResponse] = Field(default_factory=list)
    correlations: list[CorrelationResponse] = Field(default_factory=list)
    timeline_events: list[TimelineEventResponse] = Field(default_factory=list)
    timeline_quality_counts: dict[str, int] = Field(default_factory=dict)
    findings: list[FindingResponse] = Field(default_factory=list)
    risk_score_summary: CaseRiskScoreSummary
    rules_catalog: list[DetectionRuleSchema] = Field(default_factory=list)
    graph_summary: ReportGraphSummary
    methodology_notes: list[str] = Field(default_factory=list)
    limitations_and_uncertainty: list[str] = Field(default_factory=list)
    analyst_notes: str
    ai_commentary: str

    @field_validator("generated_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class ReportRecordResponse(BaseModel):
    """Metadata of a generated PDF report stored on disk."""

    report_id: UUID
    case_id: UUID
    analysis_run_id: Optional[UUID] = None
    title: str
    report_version: str
    filename: str
    file_size: int
    sha256_hash: str
    analyst_notes: Optional[str] = None
    generated_at: datetime

    @field_validator("generated_at", mode="after")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class ReportOverviewResponse(BaseModel):
    """Latest generated report status and archive list for a case."""

    case_id: UUID
    has_generated_report: bool
    latest_report: Optional[ReportRecordResponse] = None
    reports: list[ReportRecordResponse] = Field(default_factory=list)
