from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class DatasetManifestResponse(BaseModel):
    dataset_id: str
    dataset_name: str
    original_source: str
    download_date: Optional[datetime] = None
    dataset_version: str
    license_or_usage_terms: str
    sha256_checksum: Optional[str] = None
    original_file_size: Optional[int] = None
    selected_subset: str
    processing_status: str
    preprocessing_version: str
    requires_authentication: bool
    data_classification: str
    raw_file_exists: bool
    sample_file_exists: bool
    manual_download_instructions: str
    last_record_count: int = 0
    last_processed_at: Optional[datetime] = None


class DatasetListResponse(BaseModel):
    items: list[DatasetManifestResponse]
    total: int
    isolation_notice: str


class DatasetProcessRequest(BaseModel):
    source_mode: str = Field(default="sample", pattern="^(sample|raw)$")
    limit: int = Field(default=500, ge=1, le=5000)


class ResearchRecordResponse(BaseModel):
    id: str
    dataset_id: str
    data_origin: str
    source_record_ref: str
    record_type: str
    observed_timestamp: Optional[datetime] = None
    original_timestamp: Optional[str] = None
    timezone_info: Optional[str] = None
    timestamp_quality: str
    fields: dict[str, Any]
    extracted_indicators: list[dict[str, Any]]
    preprocessing_version: str


class DatasetProcessResponse(BaseModel):
    dataset_id: str
    source_mode: str
    data_origin: str
    records_parsed: int
    records_saved: int
    invalid_records: int
    duplicates_skipped: int
    sha256_checksum: str
    file_size: int
    processing_time_ms: float
    errors: list[str]
    manifest: DatasetManifestResponse


class DatasetRecordsListResponse(BaseModel):
    dataset_id: str
    items: list[ResearchRecordResponse]
    total: int


class EntityMetricBreakdown(BaseModel):
    entity_type: str
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1_score: float


class OverallEntityMetrics(BaseModel):
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1_score: float


class NlpModelInfo(BaseModel):
    model_id: str
    model_name: str
    backend: str
    is_default: bool
    is_enabled: bool
    availability_status: str
    model_version: Optional[str] = None
    model_configuration: dict[str, Any]
    supported_entity_types: list[str]
    confidence_notes: str
    is_deterministic: bool
    is_experimental_ai: bool
    unavailable_reason: Optional[str] = None


class NlpModelRegistryResponse(BaseModel):
    default_model_id: str
    models: list[NlpModelInfo]


class EvaluateNlpRequest(BaseModel):
    model_id: str = Field(default="spacy_en_core_web_sm")
    include_deterministic: bool = True


class NlpBenchmarkResultResponse(BaseModel):
    id: str
    model_id: str
    model_name: str
    model_version: Optional[str] = None
    model_configuration: dict[str, Any]
    availability_status: str
    processing_time_ms: Optional[float] = None
    supported_entity_types: list[str]
    confidence_notes: str
    is_deterministic: bool
    is_experimental_ai: bool
    sample_count: int
    malformed_outputs_rejected: int = 0
    overall_metrics: Optional[OverallEntityMetrics] = None
    per_entity_metrics: list[EntityMetricBreakdown] = []
    error_message: Optional[str] = None
    created_at: datetime


class EvaluateNlpResponse(BaseModel):
    evaluation_dataset: str
    data_origin: str
    benchmarks: list[NlpBenchmarkResultResponse]


class NlpBenchmarkListResponse(BaseModel):
    items: list[NlpBenchmarkResultResponse]
    total: int


class RunAnomalyExperimentRequest(BaseModel):
    experiment_type: str = Field(
        default="paysim_transactions",
        pattern="^(paysim_transactions|openssh_logins)$",
    )
    contamination: Optional[float] = Field(default=None, ge=0.01, le=0.5)


class AnomalyScoredRow(BaseModel):
    record_id: str
    true_label: Optional[int] = None
    predicted_anomaly: bool
    raw_decision_score: float
    relative_anomaly_rank_score: float
    features: dict[str, Any]


class AnomalyExperimentResponse(BaseModel):
    id: str
    experiment_type: str
    data_origin: str
    model_name: str
    model_version: Optional[str] = None
    feature_names: list[str]
    preprocessing_notes: str
    missing_value_strategy: str
    baseline_assumptions: str
    sample_count: int
    anomaly_count: int
    contamination: float
    processing_time_ms: Optional[float] = None
    evaluation_metrics: Optional[dict[str, Any]] = None
    scored_samples: list[AnomalyScoredRow]
    is_research_only: bool
    disclaimer: str
    created_at: datetime


class AnomalyExperimentListResponse(BaseModel):
    items: list[AnomalyExperimentResponse]
    total: int
