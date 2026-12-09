from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.utils.datetime_utils import generate_uuid, utc_now


class DatasetManifestRecord(Base):
    """Persisted metadata and processing state for isolated research datasets."""

    __tablename__ = "research_dataset_manifests"

    dataset_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_name: Mapped[str] = mapped_column(String(200), nullable=False)
    original_source: Mapped[str] = mapped_column(String(512), nullable=False)
    download_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dataset_version: Mapped[str] = mapped_column(String(128), nullable=False)
    license_or_usage_terms: Mapped[str] = mapped_column(Text, nullable=False)
    sha256_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    original_file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    selected_subset: Mapped[str] = mapped_column(Text, nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(48), nullable=False, default="not_downloaded"
    )
    preprocessing_version: Mapped[str] = mapped_column(String(32), nullable=False)
    requires_authentication: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    data_classification: Mapped[str] = mapped_column(
        String(32), nullable=False, default="research_dataset"
    )
    manual_download_instructions: Mapped[str] = mapped_column(Text, nullable=False)
    last_record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class ResearchNormalizedRecord(Base):
    """Normalized records produced by dataset-specific research processors."""

    __tablename__ = "research_normalized_records"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id",
            "source_record_ref",
            "preprocessing_version",
            name="uq_research_record_ref_ver",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    dataset_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_dataset_manifests.dataset_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    data_origin: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic_dataset"
    )
    source_record_ref: Mapped[str] = mapped_column(String(256), nullable=False)
    record_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    observed_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    original_timestamp: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    timezone_info: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    timestamp_quality: Mapped[str] = mapped_column(
        String(32), nullable=False, default="MISSING"
    )
    fields_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    extracted_indicators_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    preprocessing_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class NlpBenchmarkRun(Base):
    """Recorded NLP / deterministic NER evaluation benchmark runs."""

    __tablename__ = "research_nlp_benchmarks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    model_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    model_config_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    availability_status: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    supported_entity_types_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    confidence_notes: Mapped[str] = mapped_column(Text, nullable=False)
    is_deterministic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    is_experimental_ai: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    malformed_outputs_rejected: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    overall_metrics_json: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    per_entity_metrics_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class AnomalyExperimentRun(Base):
    """Recorded Isolation Forest anomaly detection experiment runs."""

    __tablename__ = "research_anomaly_experiments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    experiment_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    data_origin: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic_dataset"
    )
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    feature_names_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    preprocessing_notes: Mapped[str] = mapped_column(Text, nullable=False)
    missing_value_strategy: Mapped[str] = mapped_column(String(128), nullable=False)
    baseline_assumptions: Mapped[str] = mapped_column(Text, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    anomaly_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    contamination: Mapped[float] = mapped_column(Float, nullable=False, default=0.2)
    processing_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evaluation_metrics_json: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    scored_samples_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    is_research_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
