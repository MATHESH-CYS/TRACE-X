from collections import defaultdict
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.analysis import (
    AnalysisRun,
    Entity,
    EntityOccurrence,
    UnifiedEvidenceRecord,
)
from app.models.case import Case
from app.models.evidence import EvidenceItem
from app.parsers.base import ParserExecutionError
from app.parsers.registry import ParserRegistry, get_default_parser_registry
from app.schemas.analysis import (
    AnalysisFileStatus,
    AnalysisRunListResponse,
    AnalysisRunResponse,
    EntityListResponse,
    EntityOccurrenceResponse,
    EntityResponse,
    EvidenceRecordsListResponse,
    UnifiedEvidenceRecordSchema,
)
from app.services.correlation_service import build_case_correlations_for_run
from app.services.detection_service import run_detection_rules_for_run
from app.services.entity_extraction_service import extract_entities_from_text
from app.services.evidence_storage_service import resolve_evidence_path
from app.services.timeline_service import build_timeline_events_for_run
from app.utils.datetime_utils import ensure_utc, generate_uuid, utc_now


def _ensure_case_exists(db: Session, case_id: UUID) -> Case:
    case = db.get(Case, str(case_id))
    if case is None:
        raise NotFoundError(f"Case '{case_id}' was not found.")
    return case


def _serialize_run(run: AnalysisRun) -> AnalysisRunResponse:
    return AnalysisRunResponse(
        id=UUID(run.id),
        case_id=UUID(run.case_id),
        status=run.status,
        total_files=run.total_files,
        processed_files=run.processed_files,
        skipped_files=run.skipped_files,
        failed_files=run.failed_files,
        records_created=run.records_created,
        entities_extracted=run.entities_extracted,
        occurrences_created=run.occurrences_created,
        file_results=[AnalysisFileStatus(**item) for item in (run.file_results or [])],
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


def _serialize_record(row: UnifiedEvidenceRecord) -> UnifiedEvidenceRecordSchema:
    return UnifiedEvidenceRecordSchema(
        record_id=UUID(row.id),
        analysis_run_id=UUID(row.analysis_run_id),
        case_id=UUID(row.case_id),
        evidence_id=UUID(row.evidence_id),
        original_filename=row.original_filename,
        record_locator=row.record_locator,
        content=row.content,
        parsed_fields=row.parsed_fields or {},
        observed_timestamp=row.observed_timestamp,
        parser_type=row.parser_type,
        parsing_status=row.parsing_status,
    )


def run_case_analysis(
    db: Session,
    *,
    case_id: UUID,
    settings: Settings,
    registry: Optional[ParserRegistry] = None,
) -> AnalysisRunResponse:
    """Execute the full parsing and entity-extraction pipeline for a case."""
    _ensure_case_exists(db, case_id)
    parser_registry = registry or get_default_parser_registry()

    evidence_items = db.scalars(
        select(EvidenceItem)
        .where(EvidenceItem.case_id == str(case_id))
        .order_by(EvidenceItem.uploaded_at.asc())
    ).all()

    run_id = generate_uuid()
    run = AnalysisRun(
        id=run_id,
        case_id=str(case_id),
        status="running",
        total_files=len(evidence_items),
        started_at=utc_now(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Preload existing case entities to prevent duplicate entity identity creation.
    existing_entities = db.scalars(
        select(Entity).where(Entity.case_id == str(case_id))
    ).all()
    entity_index: dict[tuple[str, str], Entity] = {
        (ent.entity_type, ent.normalized_value): ent for ent in existing_entities
    }

    processed_files = 0
    skipped_files = 0
    failed_files = 0
    total_records = 0
    total_occurrences = 0
    touched_entity_ids: set[str] = set()
    file_statuses: list[dict] = []

    seen_run_occurrences: set[tuple[str, str, str, str]] = set()

    for item in evidence_items:
        parser = parser_registry.get_parser(item.file_type)
        if parser is None:
            skipped_files += 1
            item.processing_status = "skipped"
            file_statuses.append(
                AnalysisFileStatus(
                    evidence_id=UUID(item.id),
                    original_filename=item.original_filename,
                    file_type=item.file_type,
                    status="skipped",
                    error_message=f"No parser registered for '.{item.file_type}'.",
                ).model_dump(mode="json")
            )
            continue

        try:
            file_path = resolve_evidence_path(settings, item.storage_path)
            if not file_path.exists():
                raise ParserExecutionError("Evidence file is missing from controlled storage.")

            parsed_records = parser.parse(
                file_path=file_path,
                case_id=case_id,
                evidence_id=UUID(item.id),
                original_filename=item.original_filename,
                analysis_run_id=UUID(run_id),
            )

            file_records_count = 0
            file_occurrences_count = 0

            for rec in parsed_records:
                db_record = UnifiedEvidenceRecord(
                    id=str(rec.record_id),
                    analysis_run_id=run_id,
                    case_id=str(case_id),
                    evidence_id=item.id,
                    original_filename=rec.original_filename,
                    record_locator=rec.record_locator,
                    content=rec.content,
                    parsed_fields=rec.parsed_fields,
                    observed_timestamp=rec.observed_timestamp,
                    parser_type=rec.parser_type,
                    parsing_status=rec.parsing_status,
                )
                db.add(db_record)
                # Flush parent record before inserting child EntityOccurrence FKs.
                db.flush()
                file_records_count += 1

                # For CSV/JSON, build rich context from parent row/fields if available.
                context_text = rec.content
                if rec.parser_type == "csv" and isinstance(rec.parsed_fields.get("row"), dict):
                    row_summary = ", ".join(
                        f"{k}={v}" for k, v in rec.parsed_fields["row"].items() if v
                    )
                    context_text = row_summary or rec.content

                candidates = extract_entities_from_text(
                    rec.content,
                    settings=settings,
                    parsed_fields=rec.parsed_fields,
                )

                for cand in candidates:
                    ent_key = (cand.entity_type, cand.normalized_value)
                    entity_row = entity_index.get(ent_key)
                    event_ts = rec.observed_timestamp or utc_now()

                    if entity_row is None:
                        entity_row = Entity(
                            id=generate_uuid(),
                            case_id=str(case_id),
                            entity_type=cand.entity_type,
                            original_value=cand.original_value,
                            normalized_value=cand.normalized_value,
                            first_seen_at=event_ts,
                            last_seen_at=event_ts,
                        )
                        db.add(entity_row)
                        db.flush()
                        entity_index[ent_key] = entity_row
                    else:
                        if event_ts < ensure_utc(entity_row.first_seen_at):
                            entity_row.first_seen_at = event_ts
                        if event_ts > ensure_utc(entity_row.last_seen_at):
                            entity_row.last_seen_at = event_ts

                    touched_entity_ids.add(entity_row.id)

                    occ_dedup_key = (
                        entity_row.id,
                        item.id,
                        rec.record_locator,
                        cand.original_value,
                    )
                    if occ_dedup_key in seen_run_occurrences:
                        continue
                    seen_run_occurrences.add(occ_dedup_key)

                    occ_row = EntityOccurrence(
                        id=generate_uuid(),
                        analysis_run_id=run_id,
                        case_id=str(case_id),
                        entity_id=entity_row.id,
                        evidence_id=item.id,
                        record_id=db_record.id,
                        entity_type=cand.entity_type,
                        original_value=cand.original_value,
                        normalized_value=cand.normalized_value,
                        record_locator=rec.record_locator,
                        context=context_text[:1000],
                        observed_timestamp=rec.observed_timestamp,
                        extraction_method=cand.extraction_method,
                        created_at=utc_now(),
                    )
                    db.add(occ_row)
                    file_occurrences_count += 1

            item.processing_status = "parsed"
            db.commit()
            processed_files += 1
            total_records += file_records_count
            total_occurrences += file_occurrences_count
            file_statuses.append(
                AnalysisFileStatus(
                    evidence_id=UUID(item.id),
                    original_filename=item.original_filename,
                    file_type=item.file_type,
                    status="processed",
                    records_created=file_records_count,
                    occurrences_created=file_occurrences_count,
                ).model_dump(mode="json")
            )
        except Exception as exc:
            db.rollback()
            # Re-fetch run and evidence item after rollback so status updates persist cleanly.
            run = db.get(AnalysisRun, run_id)
            item = db.get(EvidenceItem, item.id)
            if item is not None:
                item.processing_status = "failed"
            failed_files += 1
            file_statuses.append(
                AnalysisFileStatus(
                    evidence_id=UUID(item.id) if item else UUID(int=0),
                    original_filename=item.original_filename if item else "unknown",
                    file_type=item.file_type if item else "unknown",
                    status="failed",
                    error_message=str(exc),
                ).model_dump(mode="json")
            )
            # Reload entity_index after rollback to stay synchronized with persisted rows.
            refreshed_entities = db.scalars(
                select(Entity).where(Entity.case_id == str(case_id))
            ).all()
            entity_index = {
                (ent.entity_type, ent.normalized_value): ent for ent in refreshed_entities
            }

    if failed_files > 0 and processed_files == 0:
        final_status = "failed"
    elif failed_files > 0:
        final_status = "completed_with_errors"
    else:
        final_status = "completed"

    run.status = final_status
    run.processed_files = processed_files
    run.skipped_files = skipped_files
    run.failed_files = failed_files
    run.records_created = total_records
    run.entities_extracted = len(touched_entity_ids)
    run.occurrences_created = total_occurrences
    run.file_results = file_statuses
    run.completed_at = utc_now()
    db.commit()
    db.refresh(run)

    build_case_correlations_for_run(
        db,
        case_id=case_id,
        analysis_run_id=UUID(run.id),
    )

    build_timeline_events_for_run(
        db,
        case_id=case_id,
        analysis_run_id=UUID(run.id),
    )

    run_detection_rules_for_run(
        db,
        case_id=case_id,
        analysis_run_id=UUID(run.id),
        settings=settings,
    )

    return _serialize_run(run)


def list_case_analysis_runs(db: Session, *, case_id: UUID) -> AnalysisRunListResponse:
    """Return analysis runs for a case ordered newest-first."""
    _ensure_case_exists(db, case_id)
    runs = db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.case_id == str(case_id))
        .order_by(AnalysisRun.started_at.desc())
    ).all()
    items = [_serialize_run(run) for run in runs]
    return AnalysisRunListResponse(items=items, total=len(items))


def get_analysis_run(db: Session, *, analysis_run_id: UUID) -> AnalysisRunResponse:
    """Fetch a single analysis run by UUID."""
    run = db.get(AnalysisRun, str(analysis_run_id))
    if run is None:
        raise NotFoundError(f"Analysis run '{analysis_run_id}' was not found.")
    return _serialize_run(run)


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


def list_case_entities(
    db: Session,
    *,
    case_id: UUID,
    entity_type: Optional[str] = None,
    search: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
) -> EntityListResponse:
    """List case entities with deduplicated provenance occurrences from the target run."""
    _ensure_case_exists(db, case_id)

    target_run_id = _resolve_target_run_id(
        db,
        case_id=str(case_id),
        requested_run_id=analysis_run_id,
    )
    if target_run_id is None:
        return EntityListResponse(case_id=case_id, analysis_run_id=None, items=[], total=0)

    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == str(case_id))
    ).all()
    filename_map = {row.id: row.original_filename for row in evidence_rows}

    occ_stmt = select(EntityOccurrence).where(
        EntityOccurrence.case_id == str(case_id),
        EntityOccurrence.analysis_run_id == target_run_id,
    )
    if entity_type:
        occ_stmt = occ_stmt.where(EntityOccurrence.entity_type == entity_type.upper())

    occ_rows = db.scalars(occ_stmt).all()
    grouped_occs: dict[str, list[EntityOccurrence]] = defaultdict(list)
    for occ in occ_rows:
        grouped_occs[occ.entity_id].append(occ)

    if not grouped_occs:
        return EntityListResponse(
            case_id=case_id,
            analysis_run_id=UUID(target_run_id),
            items=[],
            total=0,
        )

    entity_rows = db.scalars(
        select(Entity).where(
            Entity.case_id == str(case_id),
            Entity.id.in_(list(grouped_occs.keys())),
        )
    ).all()

    term = search.strip().lower() if search and search.strip() else None
    serialized_entities: list[EntityResponse] = []

    for ent in entity_rows:
        occs = grouped_occs.get(ent.id, [])
        if not occs:
            continue

        if term:
            matches_entity = (
                term in ent.normalized_value.lower()
                or term in ent.original_value.lower()
                or any(
                    term in (filename_map.get(o.evidence_id, "").lower())
                    or term in o.context.lower()
                    for o in occs
                )
            )
            if not matches_entity:
                continue

        source_filenames = sorted(
            {filename_map.get(o.evidence_id, "unknown") for o in occs}
        )
        occ_responses = [
            EntityOccurrenceResponse(
                id=UUID(o.id),
                analysis_run_id=UUID(o.analysis_run_id),
                entity_id=UUID(o.entity_id),
                case_id=UUID(o.case_id),
                evidence_id=UUID(o.evidence_id),
                original_filename=filename_map.get(o.evidence_id, "unknown"),
                record_id=UUID(o.record_id),
                record_locator=o.record_locator,
                entity_type=o.entity_type,
                original_value=o.original_value,
                normalized_value=o.normalized_value,
                context=o.context,
                observed_timestamp=o.observed_timestamp,
                extraction_method=o.extraction_method,
            )
            for o in occs
        ]
        serialized_entities.append(
            EntityResponse(
                id=UUID(ent.id),
                case_id=UUID(ent.case_id),
                entity_type=ent.entity_type,
                original_value=ent.original_value,
                normalized_value=ent.normalized_value,
                occurrence_count=len(occ_responses),
                source_filenames=source_filenames,
                first_seen_at=ent.first_seen_at,
                last_seen_at=ent.last_seen_at,
                occurrences=occ_responses,
            )
        )

    serialized_entities.sort(
        key=lambda e: (-e.occurrence_count, e.entity_type, e.normalized_value)
    )
    return EntityListResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id),
        items=serialized_entities,
        total=len(serialized_entities),
    )


def list_evidence_records(
    db: Session,
    *,
    evidence_id: UUID,
    analysis_run_id: Optional[UUID] = None,
) -> EvidenceRecordsListResponse:
    """Fetch parsed Unified Evidence Records for an evidence item."""
    evidence = db.get(EvidenceItem, str(evidence_id))
    if evidence is None:
        raise NotFoundError(f"Evidence item '{evidence_id}' was not found.")

    target_run_id: Optional[str] = None
    if analysis_run_id is not None:
        target_run_id = str(analysis_run_id)
    else:
        latest_record_run = db.scalar(
            select(UnifiedEvidenceRecord.analysis_run_id)
            .join(
                AnalysisRun,
                AnalysisRun.id == UnifiedEvidenceRecord.analysis_run_id,
            )
            .where(UnifiedEvidenceRecord.evidence_id == str(evidence_id))
            .order_by(AnalysisRun.started_at.desc())
            .limit(1)
        )
        target_run_id = latest_record_run

    if target_run_id is None:
        return EvidenceRecordsListResponse(
            evidence_id=evidence_id,
            analysis_run_id=None,
            items=[],
            total=0,
        )

    rows = db.scalars(
        select(UnifiedEvidenceRecord).where(
            UnifiedEvidenceRecord.evidence_id == str(evidence_id),
            UnifiedEvidenceRecord.analysis_run_id == target_run_id,
        )
    ).all()
    items = [_serialize_record(row) for row in rows]
    return EvidenceRecordsListResponse(
        evidence_id=evidence_id,
        analysis_run_id=UUID(target_run_id),
        items=items,
        total=len(items),
    )
