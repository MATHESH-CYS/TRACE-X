import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import UUID

from app.parsers.base import (
    BaseEvidenceParser,
    ParserExecutionError,
    parse_timestamp_value,
)
from app.schemas.analysis import UnifiedEvidenceRecordSchema

_TIMESTAMP_HINT_KEYS = ("timestamp", "time", "created_at", "observed_at", "event_time", "date", "ts")


def _extract_row_timestamp(row: dict[str, str]) -> Optional[datetime]:
    for key, value in row.items():
        if key and any(hint in key.lower() for hint in _TIMESTAMP_HINT_KEYS):
            parsed = parse_timestamp_value(value)
            if parsed is not None:
                return parsed
    for value in row.values():
        parsed = parse_timestamp_value(value)
        if parsed is not None:
            return parsed
    return None


class CsvEvidenceParser(BaseEvidenceParser):
    """Tabular CSV parser emitting `row:{n}:field:{column}` Unified Evidence Records."""

    parser_type = "csv"
    supported_extensions = ("csv",)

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
            raise ParserExecutionError(f"Failed to decode CSV file: {exc}") from exc

        try:
            reader = csv.DictReader(io.StringIO(raw_text))
            if not reader.fieldnames or all(not (h or "").strip() for h in reader.fieldnames):
                raise ParserExecutionError("CSV file is missing a valid header row.")
            clean_headers = [h.strip() if h else "" for h in reader.fieldnames]
            if any(h == "" for h in clean_headers):
                raise ParserExecutionError("CSV header contains empty column names.")

            records: list[UnifiedEvidenceRecordSchema] = []
            # Row 1 is the header; data rows start at row 2 to match spreadsheet/line numbers.
            for row_index, raw_row in enumerate(reader, start=2):
                if None in raw_row:
                    raise ParserExecutionError(
                        f"CSV row {row_index} has more columns than the header."
                    )

                clean_row = {
                    (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
                    for k, v in raw_row.items()
                }
                if not any(clean_row.values()):
                    continue

                row_timestamp = _extract_row_timestamp(clean_row)
                for field_name, cell_value in clean_row.items():
                    if not cell_value:
                        continue
                    records.append(
                        self._build_record(
                            analysis_run_id=analysis_run_id,
                            case_id=case_id,
                            evidence_id=evidence_id,
                            original_filename=original_filename,
                            record_locator=f"row:{row_index}:field:{field_name}",
                            content=cell_value,
                            parsed_fields={
                                "row_number": row_index,
                                "field_name": field_name,
                                "value": cell_value,
                                "row": clean_row,
                            },
                            observed_timestamp=row_timestamp,
                        )
                    )
        except csv.Error as exc:
            raise ParserExecutionError(f"Malformed CSV syntax: {exc}") from exc

        if not records:
            raise ParserExecutionError("CSV file contains no readable data cells.")
        return records
