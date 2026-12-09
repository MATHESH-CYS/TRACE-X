from pathlib import Path
from uuid import UUID

from app.parsers.base import (
    BaseEvidenceParser,
    ParserExecutionError,
    parse_timestamp_value,
)
from app.schemas.analysis import UnifiedEvidenceRecordSchema


class TxtEvidenceParser(BaseEvidenceParser):
    """Line-oriented plain text parser producing `line:{n}` records."""

    parser_type = "txt"
    supported_extensions = ("txt",)

    def parse(
        self,
        *,
        file_path: Path,
        case_id: UUID,
        evidence_id: UUID,
        original_filename: str,
        analysis_run_id: UUID,
    ) -> list[UnifiedEvidenceRecordSchema]:
        try:
            raw_text = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            raise ParserExecutionError(f"Failed to decode TXT file: {exc}") from exc

        records: list[UnifiedEvidenceRecordSchema] = []
        for line_number, line in enumerate(raw_text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            records.append(
                self._build_record(
                    analysis_run_id=analysis_run_id,
                    case_id=case_id,
                    evidence_id=evidence_id,
                    original_filename=original_filename,
                    record_locator=f"line:{line_number}",
                    content=stripped,
                    parsed_fields={
                        "line_number": line_number,
                        "text": stripped,
                    },
                    observed_timestamp=parse_timestamp_value(stripped),
                )
            )
        return records
