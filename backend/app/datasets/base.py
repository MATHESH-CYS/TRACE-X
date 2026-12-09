from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from app.core.config import Settings


@dataclass(frozen=True)
class NormalizedDatasetRecord:
    """Normalized record produced by an isolated research dataset processor."""

    dataset_id: str
    source_record_ref: str
    record_type: str
    observed_timestamp: Optional[datetime]
    original_timestamp: Optional[str]
    timezone_info: Optional[str]
    timestamp_quality: str
    fields: dict[str, Any] = field(default_factory=dict)
    extracted_indicators: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DatasetParseResult:
    """Structured batch result returned by a dataset-specific processor."""

    dataset_id: str
    preprocessing_version: str
    records: list[NormalizedDatasetRecord] = field(default_factory=list)
    invalid_records: int = 0
    errors: list[str] = field(default_factory=list)


class BaseDatasetProcessor(ABC):
    """Common interface for independent public research dataset processors."""

    dataset_id: str
    preprocessing_version: str = "1.0.0"
    is_optional: bool = False

    @abstractmethod
    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        """Read and normalize records from a local dataset file without mutating it."""
