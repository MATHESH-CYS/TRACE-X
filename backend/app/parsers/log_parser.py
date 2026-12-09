import re
from pathlib import Path
from uuid import UUID

from app.parsers.base import (
    BaseEvidenceParser,
    ParserExecutionError,
    parse_timestamp_value,
)
from app.schemas.analysis import UnifiedEvidenceRecordSchema

_SEVERITY_RE = re.compile(r"\b(DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|ALERT|CRITICAL|FATAL)\b", re.I)
_KV_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_.-]{0,31})=(\"[^\"]*\"|\S+)")


class LogEvidenceParser(BaseEvidenceParser):
    """Structured log line parser preserving `line:{n}`, severity, key-values, and UTC timestamp."""

    parser_type = "log"
    supported_extensions = ("log",)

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
            raise ParserExecutionError(f"Failed to decode LOG file: {exc}") from exc

        records: list[UnifiedEvidenceRecordSchema] = []
        for line_number, line in enumerate(raw_text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue

            severity_match = _SEVERITY_RE.search(stripped)
            severity = severity_match.group(1).upper() if severity_match else None

            kv_pairs: dict[str, str] = {}
            for key, raw_val in _KV_RE.findall(stripped):
                kv_pairs[key] = raw_val.strip('"')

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
                        "severity": severity,
                        "key_values": kv_pairs,
                        "message": stripped,
                    },
                    observed_timestamp=parse_timestamp_value(stripped),
                )
            )
        return records
