import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import UUID, uuid4

from app.schemas.analysis import UnifiedEvidenceRecordSchema

MAX_RECORD_CONTENT_CHARS = 4000

_ISO_TS_RE = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\b"
)
_SLASH_TS_RE = re.compile(
    r"\b(\d{4}/\d{2}/\d{2}[T ]\d{2}:\d{2}:\d{2})\b"
)


class ParserExecutionError(Exception):
    """Raised when a parser fails on structurally invalid or unreadable input."""


def parse_timestamp_value(raw_value: Any) -> Optional[datetime]:
    """Parse common ISO-8601 and log timestamps into UTC-aware datetime or None."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None

    match = _ISO_TS_RE.search(text)
    if match:
        candidate = match.group(1).replace(" ", "T")
        if candidate.endswith("Z"):
            candidate = candidate[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(candidate)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            pass

    slash_match = _SLASH_TS_RE.search(text)
    if slash_match:
        normalized = slash_match.group(1).replace("/", "-").replace(" ", "T")
        try:
            return datetime.fromisoformat(normalized).replace(tzinfo=timezone.utc)
        except ValueError:
            pass

    return None


def bound_content(text: str) -> str:
    """Safely bound stored content snippet size."""
    if len(text) <= MAX_RECORD_CONTENT_CHARS:
        return text
    return text[: MAX_RECORD_CONTENT_CHARS - 3] + "..."


class BaseEvidenceParser(ABC):
    """Common interface implemented by all file-type parsers."""

    parser_type: str = "base"
    supported_extensions: tuple[str, ...] = ()

    @abstractmethod
    def parse(
        self,
        *,
        file_path: Path,
        case_id: UUID,
        evidence_id: UUID,
        original_filename: str,
        analysis_run_id: UUID,
    ) -> list[UnifiedEvidenceRecordSchema]:
        """Parse an evidence file into Unified Evidence Records."""

    def _build_record(
        self,
        *,
        analysis_run_id: UUID,
        case_id: UUID,
        evidence_id: UUID,
        original_filename: str,
        record_locator: str,
        content: str,
        parsed_fields: dict[str, Any],
        observed_timestamp: Optional[datetime] = None,
        parsing_status: str = "parsed",
    ) -> UnifiedEvidenceRecordSchema:
        return UnifiedEvidenceRecordSchema(
            record_id=uuid4(),
            analysis_run_id=analysis_run_id,
            case_id=case_id,
            evidence_id=evidence_id,
            original_filename=original_filename,
            record_locator=record_locator,
            content=bound_content(content),
            parsed_fields=parsed_fields,
            observed_timestamp=observed_timestamp,
            parser_type=self.parser_type,
            parsing_status=parsing_status,
        )
