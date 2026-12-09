import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.analysis import (
    AnalysisRun,
    Entity,
    EntityOccurrence,
    UnifiedEvidenceRecord,
)
from app.models.case import Case
from app.models.evidence import EvidenceItem
from app.models.timeline_findings import TimelineEvent
from app.schemas.timeline_findings import (
    AssociatedEntitySummary,
    TimelineEventResponse,
    TimelineListResponse,
)
from app.utils.datetime_utils import ensure_utc, generate_uuid

_TZ_ISO_RE = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2}))\b"
)
_NAIVE_ISO_RE = re.compile(
    r"\b(\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?)\b"
)
_SLASH_AMBIG_RE = re.compile(
    r"\b(\d{1,2}/\d{1,2}/\d{2,4}(?:[T ]\d{2}:\d{2}:\d{2})?)\b"
)
_EMAIL_DATE_HEADER_RE = re.compile(
    r"(?:^|\b)Date:\s*([A-Za-z]{3},\s*\d{1,2}\s+[A-Za-z]{3}\s+\d{4}\s+\d{2}:\d{2}:\d{2}(?:\s*[+-]\d{4}|\s*[A-Z]{2,4})?)",
    re.IGNORECASE,
)
_RFC2822_RE = re.compile(
    r"\b([A-Za-z]{3},\s*\d{1,2}\s+[A-Za-z]{3}\s+\d{4}\s+\d{2}:\d{2}:\d{2}\s*(?:[+-]\d{4}|GMT|UTC))\b"
)
_TS_FIELD_NAMES = frozenset(
    {"timestamp", "time", "created_at", "generated_at", "observed_at", "event_time", "date", "ts"}
)


@dataclass(frozen=True)
class ParsedTimestamp:
    """Result of explicit multi-format timestamp inspection."""

    original_timestamp: Optional[str]
    normalized_timestamp: Optional[datetime]
    timezone_info: Optional[str]
    timestamp_quality: str


def _format_tz_info(dt: datetime) -> str:
    offset = dt.utcoffset()
    if offset is None:
        return "unknown"
    total_minutes = int(offset.total_seconds() // 60)
    if total_minutes == 0:
        return "UTC"
    sign = "+" if total_minutes >= 0 else "-"
    abs_min = abs(total_minutes)
    return f"{sign}{abs_min // 60:02d}:{abs_min % 60:02d}"


def parse_explicit_timestamp(
    raw_text: str,
    *,
    is_explicit_timestamp_field: bool = False,
) -> ParsedTimestamp:
    """
    Parse timestamps using explicit handlers without silently assuming unknown timezones.

    Quality classifications:
    - EXACT_TZ: Explicit timezone offset or UTC/GMT indicator present.
    - AMBIGUOUS_NO_TIMEZONE: Valid date/time without timezone information.
    - AMBIGUOUS_FORMAT: Slash-separated DD/MM vs MM/DD ambiguity.
    - INVALID: Present in an explicit timestamp field (or Date header) but malformed.
    - MISSING: No timestamp present.
    """
    text = (raw_text or "").strip()
    if not text:
        return ParsedTimestamp(None, None, None, "MISSING")

    # 1. Explicit ISO-8601 with timezone (Z or +/-HH:MM)
    tz_match = _TZ_ISO_RE.search(text)
    if tz_match:
        raw_val = tz_match.group(1)
        candidate = raw_val.replace(" ", "T")
        if candidate.endswith("Z"):
            candidate = candidate[:-1] + "+00:00"
        elif re.search(r"[+-]\d{4}$", candidate):
            candidate = candidate[:-2] + ":" + candidate[-2:]
        try:
            dt = datetime.fromisoformat(candidate)
            return ParsedTimestamp(
                original_timestamp=raw_val,
                normalized_timestamp=dt.astimezone(timezone.utc),
                timezone_info=_format_tz_info(dt),
                timestamp_quality="EXACT_TZ",
            )
        except ValueError:
            return ParsedTimestamp(raw_val, None, None, "INVALID")

    # 2. RFC-2822 / Email Date header
    rfc_match = _EMAIL_DATE_HEADER_RE.search(text) or _RFC2822_RE.search(text)
    if rfc_match:
        raw_val = rfc_match.group(1).strip()
        try:
            dt = parsedate_to_datetime(raw_val)
            if dt.tzinfo is not None:
                return ParsedTimestamp(
                    original_timestamp=raw_val,
                    normalized_timestamp=dt.astimezone(timezone.utc),
                    timezone_info=_format_tz_info(dt),
                    timestamp_quality="EXACT_TZ",
                )
            return ParsedTimestamp(raw_val, None, "unknown", "AMBIGUOUS_NO_TIMEZONE")
        except (TypeError, ValueError):
            return ParsedTimestamp(raw_val, None, None, "INVALID")

    # 3. Explicit naive YYYY-MM-DD HH:MM:SS without timezone -> do NOT assume UTC
    naive_match = _NAIVE_ISO_RE.search(text)
    if naive_match:
        raw_val = naive_match.group(1)
        normalized_sep = raw_val.replace("/", "-").replace(" ", "T")
        try:
            datetime.fromisoformat(normalized_sep)
            return ParsedTimestamp(
                original_timestamp=raw_val,
                normalized_timestamp=None,
                timezone_info="unknown",
                timestamp_quality="AMBIGUOUS_NO_TIMEZONE",
            )
        except ValueError:
            return ParsedTimestamp(raw_val, None, None, "INVALID")

    # 4. Slash ambiguous DD/MM/YYYY vs MM/DD/YYYY
    slash_match = _SLASH_AMBIG_RE.search(text)
    if slash_match:
        return ParsedTimestamp(
            original_timestamp=slash_match.group(1),
            normalized_timestamp=None,
            timezone_info="unknown",
            timestamp_quality="AMBIGUOUS_FORMAT",
        )

    # 5. If this value came from an explicit timestamp column/key, flag malformed values
    if is_explicit_timestamp_field:
        return ParsedTimestamp(text[:128], None, None, "INVALID")

    # Detect malformed YYYY-MM-DD patterns in free text (e.g. 2026-99-99T00:00:00Z)
    bad_iso = re.search(r"\b(\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}:\d{2}[^\s]*)?)\b", text)
    if bad_iso and not re.match(r"^\d{4}-\d{2}-\d{2}$", bad_iso.group(1)):
        return ParsedTimestamp(bad_iso.group(1), None, None, "INVALID")

    return ParsedTimestamp(None, None, None, "MISSING")


def _classify_event_type(
    *,
    parser_type: str,
    filename: str,
    text: str,
    entity_types: set[str],
    field_keys: set[str],
) -> str:
    lower_text = text.lower()
    lower_name = filename.lower()
    lower_keys = {k.lower() for k in field_keys}

    if any(
        kw in lower_text
        for kw in ("failed password", "authentication failure", "invalid user", "login failed", "auth_failed")
    ):
        return "AUTH_FAILED"
    if any(kw in lower_text for kw in ("accepted publickey", "accepted password", "login succeeded", "auth_success")):
        return "AUTH_SUCCESS"
    if "TRANSACTION_ID" in entity_types or "tx" in lower_name or "transaction" in lower_name or bool(
        lower_keys & {"amount", "tx_amount", "transaction_amount", "transaction_id", "txn_id"}
    ):
        return "TRANSACTION"
    if "email" in lower_name or "from:" in lower_text or "subject:" in lower_text or (
        "EMAIL" in entity_types and parser_type == "txt"
    ):
        return "EMAIL_ACTIVITY"
    if "netflow" in lower_name or ({"src_ip", "dst_ip"} <= lower_keys) or "dns_query" in lower_text:
        return "NETWORK_FLOW"
    if parser_type == "json":
        return "JSON_ACTIVITY"
    if parser_type == "log":
        return "LOG_EVENT"
    return "TEXT_RECORD"


def _json_group_key(record_locator: str) -> str:
    """Group leaf JSONPaths into their enclosing JSON object/array item."""
    if "." not in record_locator:
        return record_locator
    parent, _, _ = record_locator.rpartition(".")
    return parent or "$"


def _ensure_case_exists(db: Session, case_id: UUID) -> Case:
    case = db.get(Case, str(case_id))
    if case is None:
        raise NotFoundError(f"Case '{case_id}' was not found.")
    return case


def _resolve_target_run_id(
    db: Session,
    *,
    case_id: str,
    requested_run_id: Optional[UUID],
) -> Optional[str]:
    if requested_run_id is not None:
        run = db.get(AnalysisRun, str(requested_run_id))
        if run is None or run.case_id != case_id:
            raise NotFoundError(
                f"Analysis run '{requested_run_id}' was not found for case '{case_id}'."
            )
        return run.id

    latest_run = db.scalar(
        select(AnalysisRun)
        .where(AnalysisRun.case_id == case_id)
        .order_by(AnalysisRun.started_at.desc())
        .limit(1)
    )
    return latest_run.id if latest_run else None


def build_timeline_events_for_run(
    db: Session,
    *,
    case_id: UUID,
    analysis_run_id: UUID,
) -> list[TimelineEvent]:
    """Reconstruct timeline events from Unified Evidence Records for an analysis run."""
    case_id_str = str(case_id)
    run_id_str = str(analysis_run_id)

    # Idempotency guard if already built for this run
    existing = db.scalars(
        select(TimelineEvent).where(TimelineEvent.analysis_run_id == run_id_str)
    ).all()
    if existing:
        return list(existing)

    records = db.scalars(
        select(UnifiedEvidenceRecord).where(
            UnifiedEvidenceRecord.case_id == case_id_str,
            UnifiedEvidenceRecord.analysis_run_id == run_id_str,
        )
    ).all()
    if not records:
        return []

    occ_rows = db.scalars(
        select(EntityOccurrence).where(
            EntityOccurrence.case_id == case_id_str,
            EntityOccurrence.analysis_run_id == run_id_str,
        )
    ).all()

    occs_by_record: dict[str, list[EntityOccurrence]] = defaultdict(list)
    for occ in occ_rows:
        occs_by_record[occ.record_id].append(occ)

    records_by_evidence: dict[str, list[UnifiedEvidenceRecord]] = defaultdict(list)
    for rec in records:
        records_by_evidence[rec.evidence_id].append(rec)

    created_events: list[TimelineEvent] = []
    sequence_counter = 0

    for evidence_id, ev_records in records_by_evidence.items():
        first_rec = ev_records[0]
        parser_type = first_rec.parser_type

        if parser_type == "csv":
            rows_grouped: dict[int, list[UnifiedEvidenceRecord]] = defaultdict(list)
            for r in ev_records:
                row_num = int((r.parsed_fields or {}).get("row_number", 0))
                rows_grouped[row_num].append(r)

            for row_num in sorted(rows_grouped.keys()):
                cell_recs = rows_grouped[row_num]
                primary = cell_recs[0]
                row_dict = (primary.parsed_fields or {}).get("row") or {}
                ts_parsed = ParsedTimestamp(None, None, None, "MISSING")
                for key, val in row_dict.items():
                    if key and any(hint in key.lower() for hint in _TS_FIELD_NAMES) and str(val).strip():
                        ts_parsed = parse_explicit_timestamp(str(val), is_explicit_timestamp_field=True)
                        break
                if ts_parsed.timestamp_quality == "MISSING":
                    for val in row_dict.values():
                        candidate = parse_explicit_timestamp(str(val))
                        if candidate.timestamp_quality != "MISSING":
                            ts_parsed = candidate
                            break

                row_occs = [o for cr in cell_recs for o in occs_by_record.get(cr.id, [])]
                entity_ids, entity_summaries, entity_types = _collect_entity_metadata(row_occs)
                summary_text = ", ".join(f"{k}={v}" for k, v in row_dict.items() if v)
                ev_type = _classify_event_type(
                    parser_type="csv",
                    filename=primary.original_filename,
                    text=summary_text,
                    entity_types=entity_types,
                    field_keys=set(row_dict.keys()),
                )
                sequence_counter += 1
                event_row = TimelineEvent(
                    id=generate_uuid(),
                    case_id=case_id_str,
                    analysis_run_id=run_id_str,
                    evidence_id=evidence_id,
                    record_id=primary.id,
                    original_filename=primary.original_filename,
                    original_timestamp=ts_parsed.original_timestamp,
                    normalized_timestamp=ts_parsed.normalized_timestamp,
                    timezone_info=ts_parsed.timezone_info,
                    timestamp_quality=ts_parsed.timestamp_quality,
                    event_type=ev_type,
                    description=summary_text[:1000],
                    associated_entity_ids=entity_ids,
                    associated_entities_summary=entity_summaries,
                    source_record_locator=f"row:{row_num}",
                    source_sequence=sequence_counter,
                )
                db.add(event_row)
                created_events.append(event_row)

        elif parser_type == "json":
            grouped_json: dict[str, list[UnifiedEvidenceRecord]] = defaultdict(list)
            group_order: list[str] = []
            for r in ev_records:
                gkey = _json_group_key(r.record_locator)
                if gkey not in grouped_json:
                    group_order.append(gkey)
                grouped_json[gkey].append(r)

            root_ts = ParsedTimestamp(None, None, None, "MISSING")
            if "$" in grouped_json:
                for r in grouped_json["$"]:
                    fn = str((r.parsed_fields or {}).get("field_name") or "").lower()
                    if any(hint in fn for hint in _TS_FIELD_NAMES):
                        root_ts = parse_explicit_timestamp(r.content, is_explicit_timestamp_field=True)
                        if root_ts.timestamp_quality != "MISSING":
                            break

            has_non_root_groups = any(k != "$" for k in group_order)
            for gkey in group_order:
                if gkey == "$" and has_non_root_groups:
                    root_occs = [o for r in grouped_json["$"] for o in occs_by_record.get(r.id, [])]
                    if not root_occs:
                        continue

                obj_recs = grouped_json[gkey]
                primary = obj_recs[0]
                ts_parsed = ParsedTimestamp(None, None, None, "MISSING")
                field_keys: set[str] = set()
                parts: list[str] = []

                for r in obj_recs:
                    fname = str((r.parsed_fields or {}).get("field_name") or "")
                    if fname:
                        field_keys.add(fname)
                        parts.append(f"{fname}={r.content}")
                    else:
                        parts.append(r.content)
                    if ts_parsed.timestamp_quality == "MISSING" and any(
                        hint in fname.lower() for hint in _TS_FIELD_NAMES
                    ):
                        ts_parsed = parse_explicit_timestamp(r.content, is_explicit_timestamp_field=True)

                if ts_parsed.timestamp_quality == "MISSING":
                    for r in obj_recs:
                        cand = parse_explicit_timestamp(r.content)
                        if cand.timestamp_quality != "MISSING":
                            ts_parsed = cand
                            break
                if ts_parsed.timestamp_quality == "MISSING" and root_ts.timestamp_quality != "MISSING":
                    ts_parsed = root_ts

                obj_occs = [o for r in obj_recs for o in occs_by_record.get(r.id, [])]
                entity_ids, entity_summaries, entity_types = _collect_entity_metadata(obj_occs)
                summary_text = ", ".join(parts)
                ev_type = _classify_event_type(
                    parser_type="json",
                    filename=primary.original_filename,
                    text=summary_text,
                    entity_types=entity_types,
                    field_keys=field_keys,
                )
                sequence_counter += 1
                event_row = TimelineEvent(
                    id=generate_uuid(),
                    case_id=case_id_str,
                    analysis_run_id=run_id_str,
                    evidence_id=evidence_id,
                    record_id=primary.id,
                    original_filename=primary.original_filename,
                    original_timestamp=ts_parsed.original_timestamp,
                    normalized_timestamp=ts_parsed.normalized_timestamp,
                    timezone_info=ts_parsed.timezone_info,
                    timestamp_quality=ts_parsed.timestamp_quality,
                    event_type=ev_type,
                    description=summary_text[:1000],
                    associated_entity_ids=entity_ids,
                    associated_entities_summary=entity_summaries,
                    source_record_locator=gkey,
                    source_sequence=sequence_counter,
                )
                db.add(event_row)
                created_events.append(event_row)

        else:
            # TXT & LOG: preserve line order and line-level timestamp quality
            for r in ev_records:
                is_date_header = bool(re.match(r"^\s*Date\s*:", r.content, re.I))
                ts_parsed = parse_explicit_timestamp(
                    r.content,
                    is_explicit_timestamp_field=is_date_header,
                )
                line_occs = occs_by_record.get(r.id, [])
                entity_ids, entity_summaries, entity_types = _collect_entity_metadata(line_occs)
                kv_keys = set(((r.parsed_fields or {}).get("key_values") or {}).keys())
                ev_type = _classify_event_type(
                    parser_type=parser_type,
                    filename=r.original_filename,
                    text=r.content,
                    entity_types=entity_types,
                    field_keys=kv_keys,
                )
                sequence_counter += 1
                event_row = TimelineEvent(
                    id=generate_uuid(),
                    case_id=case_id_str,
                    analysis_run_id=run_id_str,
                    evidence_id=evidence_id,
                    record_id=r.id,
                    original_filename=r.original_filename,
                    original_timestamp=ts_parsed.original_timestamp,
                    normalized_timestamp=ts_parsed.normalized_timestamp,
                    timezone_info=ts_parsed.timezone_info,
                    timestamp_quality=ts_parsed.timestamp_quality,
                    event_type=ev_type,
                    description=r.content[:1000],
                    associated_entity_ids=entity_ids,
                    associated_entities_summary=entity_summaries,
                    source_record_locator=r.record_locator,
                    source_sequence=sequence_counter,
                )
                db.add(event_row)
                created_events.append(event_row)

    db.commit()
    return created_events


def _collect_entity_metadata(
    occs: list[EntityOccurrence],
) -> tuple[list[str], list[dict[str, str]], set[str]]:
    seen_ids: set[str] = set()
    entity_ids: list[str] = []
    summaries: list[dict[str, str]] = []
    entity_types: set[str] = set()
    for occ in occs:
        entity_types.add(occ.entity_type)
        if occ.entity_id not in seen_ids:
            seen_ids.add(occ.entity_id)
            entity_ids.append(occ.entity_id)
            summaries.append(
                {
                    "entity_id": occ.entity_id,
                    "entity_type": occ.entity_type,
                    "normalized_value": occ.normalized_value,
                }
            )
    return entity_ids, summaries, entity_types


def _serialize_event(ev: TimelineEvent) -> TimelineEventResponse:
    return TimelineEventResponse(
        event_id=UUID(ev.id),
        case_id=UUID(ev.case_id),
        analysis_run_id=UUID(ev.analysis_run_id),
        evidence_id=UUID(ev.evidence_id),
        record_id=UUID(ev.record_id),
        original_filename=ev.original_filename,
        original_timestamp=ev.original_timestamp,
        normalized_timestamp=ev.normalized_timestamp,
        timezone_info=ev.timezone_info,
        timestamp_quality=ev.timestamp_quality,
        event_type=ev.event_type,
        description=ev.description,
        associated_entity_ids=[UUID(x) for x in (ev.associated_entity_ids or [])],
        associated_entities=[
            AssociatedEntitySummary(**item)
            for item in (ev.associated_entities_summary or [])
        ],
        source_record_locator=ev.source_record_locator,
    )


def _filter_events(
    events: list[TimelineEvent],
    *,
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    event_type: Optional[str],
    source_file: Optional[str],
    entity_id: Optional[UUID],
    timestamp_quality: Optional[str] = None,
) -> list[TimelineEvent]:
    type_filter = event_type.strip().upper() if event_type and event_type.strip() else None
    file_filter = source_file.strip().lower() if source_file and source_file.strip() else None
    quality_filter = timestamp_quality.strip().upper() if timestamp_quality and timestamp_quality.strip() else None
    ent_id_str = str(entity_id) if entity_id else None

    start_utc = ensure_utc(start_date) if start_date else None
    end_utc = ensure_utc(end_date) if end_date else None

    filtered: list[TimelineEvent] = []
    for ev in events:
        if type_filter and ev.event_type != type_filter:
            continue
        if file_filter and file_filter not in ev.original_filename.lower():
            continue
        if quality_filter and ev.timestamp_quality != quality_filter:
            continue
        if ent_id_str and ent_id_str not in (ev.associated_entity_ids or []):
            continue
        if start_utc or end_utc:
            if ev.normalized_timestamp is None:
                continue
            ev_ts = ensure_utc(ev.normalized_timestamp)
            if start_utc and ev_ts < start_utc:
                continue
            if end_utc and ev_ts > end_utc:
                continue
        filtered.append(ev)
    return filtered


def get_case_timeline(
    db: Session,
    *,
    case_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    event_type: Optional[str] = None,
    source_file: Optional[str] = None,
    entity_id: Optional[UUID] = None,
    include_uncomparable: bool = True,
    sort_order: str = "asc",
    analysis_run_id: Optional[UUID] = None,
    limit: int = 100,
    offset: int = 0,
) -> TimelineListResponse:
    """Return chronologically ordered comparable events plus flagged uncomparable events."""
    _ensure_case_exists(db, case_id)
    target_run_id = _resolve_target_run_id(
        db,
        case_id=str(case_id),
        requested_run_id=analysis_run_id,
    )
    if target_run_id is None:
        return TimelineListResponse(
            case_id=case_id,
            analysis_run_id=None,
            items=[],
            uncomparable_items=[],
            total=0,
            comparable_count=0,
            ambiguous_count=0,
            missing_count=0,
            invalid_count=0,
            limit=limit,
            offset=offset,
        )

    all_events = db.scalars(
        select(TimelineEvent)
        .where(
            TimelineEvent.case_id == str(case_id),
            TimelineEvent.analysis_run_id == target_run_id,
        )
        .order_by(TimelineEvent.source_sequence.asc())
    ).all()

    filtered = _filter_events(
        list(all_events),
        start_date=start_date,
        end_date=end_date,
        event_type=event_type,
        source_file=source_file,
        entity_id=entity_id,
    )

    comparable = [ev for ev in filtered if ev.normalized_timestamp is not None]
    uncomparable = [ev for ev in filtered if ev.normalized_timestamp is None]

    # Stable sort: equal timestamps preserve source_sequence order without inventing order.
    reverse = sort_order.lower() == "desc"
    comparable.sort(
        key=lambda ev: ensure_utc(ev.normalized_timestamp),
        reverse=reverse,
    )
    if reverse:
        # Maintain exact source order among equal timestamps even when descending.
        # Group equal timestamps cleanly:
        comparable.sort(
            key=lambda ev: (
                -ensure_utc(ev.normalized_timestamp).timestamp(),
                ev.source_sequence,
            )
        )

    ambiguous_count = sum(
        1 for ev in filtered if ev.timestamp_quality in {"AMBIGUOUS_NO_TIMEZONE", "AMBIGUOUS_FORMAT"}
    )
    missing_count = sum(1 for ev in filtered if ev.timestamp_quality == "MISSING")
    invalid_count = sum(1 for ev in filtered if ev.timestamp_quality == "INVALID")

    paged = comparable[offset : offset + limit]
    return TimelineListResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id),
        items=[_serialize_event(ev) for ev in paged],
        uncomparable_items=[_serialize_event(ev) for ev in uncomparable] if include_uncomparable else [],
        total=len(comparable),
        comparable_count=len(comparable),
        ambiguous_count=ambiguous_count,
        missing_count=missing_count,
        invalid_count=invalid_count,
        limit=limit,
        offset=offset,
    )


def list_case_events(
    db: Session,
    *,
    case_id: UUID,
    timestamp_quality: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    event_type: Optional[str] = None,
    source_file: Optional[str] = None,
    entity_id: Optional[UUID] = None,
    analysis_run_id: Optional[UUID] = None,
    limit: int = 100,
    offset: int = 0,
) -> TimelineListResponse:
    """List all extracted events (comparable and flagged uncomparable) with filters."""
    _ensure_case_exists(db, case_id)
    target_run_id = _resolve_target_run_id(
        db,
        case_id=str(case_id),
        requested_run_id=analysis_run_id,
    )
    if target_run_id is None:
        return TimelineListResponse(
            case_id=case_id,
            analysis_run_id=None,
            items=[],
            uncomparable_items=[],
            total=0,
            comparable_count=0,
            ambiguous_count=0,
            missing_count=0,
            invalid_count=0,
            limit=limit,
            offset=offset,
        )

    all_events = db.scalars(
        select(TimelineEvent)
        .where(
            TimelineEvent.case_id == str(case_id),
            TimelineEvent.analysis_run_id == target_run_id,
        )
        .order_by(TimelineEvent.source_sequence.asc())
    ).all()

    filtered = _filter_events(
        list(all_events),
        start_date=start_date,
        end_date=end_date,
        event_type=event_type,
        source_file=source_file,
        entity_id=entity_id,
        timestamp_quality=timestamp_quality,
    )

    comparable_count = sum(1 for ev in filtered if ev.normalized_timestamp is not None)
    ambiguous_count = sum(
        1 for ev in filtered if ev.timestamp_quality in {"AMBIGUOUS_NO_TIMEZONE", "AMBIGUOUS_FORMAT"}
    )
    missing_count = sum(1 for ev in filtered if ev.timestamp_quality == "MISSING")
    invalid_count = sum(1 for ev in filtered if ev.timestamp_quality == "INVALID")

    paged = filtered[offset : offset + limit]
    return TimelineListResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id),
        items=[_serialize_event(ev) for ev in paged],
        uncomparable_items=[],
        total=len(filtered),
        comparable_count=comparable_count,
        ambiguous_count=ambiguous_count,
        missing_count=missing_count,
        invalid_count=invalid_count,
        limit=limit,
        offset=offset,
    )
