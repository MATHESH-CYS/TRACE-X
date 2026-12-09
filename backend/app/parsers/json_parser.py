import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from app.parsers.base import (
    BaseEvidenceParser,
    ParserExecutionError,
    parse_timestamp_value,
)
from app.schemas.analysis import UnifiedEvidenceRecordSchema

_TIMESTAMP_HINT_KEYS = ("timestamp", "time", "created_at", "generated_at", "observed_at", "date", "ts")


def _extract_object_timestamp(obj: dict[str, Any]) -> Optional[datetime]:
    for key, value in obj.items():
        if isinstance(value, (str, int, float)) and any(
            hint in key.lower() for hint in _TIMESTAMP_HINT_KEYS
        ):
            parsed = parse_timestamp_value(value)
            if parsed is not None:
                return parsed
    return None


class JsonEvidenceParser(BaseEvidenceParser):
    """Recursive JSON parser preserving exact JSONPath / array-index locators."""

    parser_type = "json"
    supported_extensions = ("json",)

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
            payload = json.loads(raw_text)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParserExecutionError(f"Malformed JSON file: {exc}") from exc

        records: list[UnifiedEvidenceRecordSchema] = []

        def walk(
            node: Any,
            json_path: str,
            field_name: Optional[str],
            inherited_ts: Optional[datetime],
        ) -> None:
            if isinstance(node, dict):
                local_ts = _extract_object_timestamp(node) or inherited_ts
                for key, value in node.items():
                    child_path = f"{json_path}.{key}"
                    walk(value, child_path, str(key), local_ts)
            elif isinstance(node, list):
                for index, item in enumerate(node):
                    child_path = f"{json_path}[{index}]"
                    walk(item, child_path, field_name, inherited_ts)
            elif isinstance(node, (str, int, float)) and not isinstance(node, bool):
                text_val = str(node).strip()
                if not text_val:
                    return
                ts = parse_timestamp_value(text_val) or inherited_ts
                records.append(
                    self._build_record(
                        analysis_run_id=analysis_run_id,
                        case_id=case_id,
                        evidence_id=evidence_id,
                        original_filename=original_filename,
                        record_locator=json_path,
                        content=text_val,
                        parsed_fields={
                            "json_path": json_path,
                            "field_name": field_name,
                            "value": node,
                        },
                        observed_timestamp=ts,
                    )
                )

        walk(payload, "$", None, None)
        return records
