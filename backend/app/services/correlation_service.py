from collections import defaultdict
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.analysis import AnalysisRun, Entity, EntityOccurrence
from app.models.case import Case
from app.models.correlation import (
    CorrelationRule,
    Relationship,
    RelationshipOccurrence,
)
from app.models.evidence import EvidenceItem
from app.schemas.correlation import (
    CoOccurringEntityResponse,
    CorrelationListResponse,
    CorrelationResponse,
    CorrelationRuleSummary,
    CorrelationSummaryResponse,
    EntityEvidenceLinkResponse,
    RelatedEntitiesResponse,
    SourceRecordReference,
)
from app.utils.datetime_utils import generate_uuid, utc_now

SUPPORTED_ENTITY_TYPES = frozenset({"EMAIL", "PHONE", "IP", "URL", "TRANSACTION_ID"})

RULE_CROSS_SOURCE_EXACT = "CORR_EXACT_MULTI_FILE_V1"
RULE_ENTITY_EVIDENCE_LINK = "GRAPH_ENTITY_EVIDENCE_LINK_V1"

DEFAULT_RULES = (
    {
        "id": RULE_CROSS_SOURCE_EXACT,
        "name": "Cross-Source Exact Normalized Match",
        "description": (
            "Identifies identical normalized entities of the same entity type appearing "
            "across two or more distinct evidence files within the same investigation case."
        ),
        "relationship_type": "CROSS_SOURCE_EXACT_MATCH",
    },
    {
        "id": RULE_ENTITY_EVIDENCE_LINK,
        "name": "Entity-to-Evidence Provenance Link",
        "description": (
            "Links a normalized entity to each source evidence file containing supporting "
            "occurrence records for traceability and relationship graph construction."
        ),
        "relationship_type": "APPEARS_IN_EVIDENCE",
    },
)


def _ensure_case_exists(db: Session, case_id: UUID) -> Case:
    case = db.get(Case, str(case_id))
    if case is None:
        raise NotFoundError(f"Case '{case_id}' was not found.")
    return case


def _ensure_correlation_rules(db: Session) -> None:
    existing_ids = set(db.scalars(select(CorrelationRule.id)).all())
    added = False
    for rule_def in DEFAULT_RULES:
        if rule_def["id"] not in existing_ids:
            db.add(CorrelationRule(**rule_def, is_active=True))
            added = True
    if added:
        db.flush()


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


def _build_record_ref(
    occ: EntityOccurrence,
    filename_map: dict[str, str],
) -> dict:
    return SourceRecordReference(
        occurrence_id=UUID(occ.id),
        evidence_id=UUID(occ.evidence_id),
        original_filename=filename_map.get(occ.evidence_id, "unknown"),
        record_id=UUID(occ.record_id),
        record_locator=occ.record_locator,
        original_value=occ.original_value,
        observed_timestamp=occ.observed_timestamp,
        context=occ.context,
    ).model_dump(mode="json")


def _insert_relationship_with_refs(
    db: Session,
    *,
    case_id: str,
    analysis_run_id: str,
    source_entity_id: str,
    target_entity_id: Optional[str],
    target_evidence_id: Optional[str],
    relationship_type: str,
    rule_id: str,
    dedup_key: str,
    explanation: str,
    source_file_count: int,
    occs: list[EntityOccurrence],
    filename_map: dict[str, str],
) -> Relationship:
    rel_id = generate_uuid()
    supporting_occ_ids = [o.id for o in occs]
    supporting_ev_ids = sorted({o.evidence_id for o in occs})
    record_refs = [_build_record_ref(o, filename_map) for o in occs]

    rel = Relationship(
        id=rel_id,
        case_id=case_id,
        analysis_run_id=analysis_run_id,
        source_entity_id=source_entity_id,
        target_entity_id=target_entity_id,
        target_evidence_id=target_evidence_id,
        relationship_type=relationship_type,
        rule_id=rule_id,
        dedup_key=dedup_key,
        explanation=explanation,
        source_file_count=source_file_count,
        occurrence_count=len(occs),
        supporting_occurrence_ids=supporting_occ_ids,
        supporting_evidence_ids=supporting_ev_ids,
        source_record_references=record_refs,
        created_at=utc_now(),
    )
    db.add(rel)
    db.flush()

    for occ in occs:
        db.add(
            RelationshipOccurrence(
                id=generate_uuid(),
                relationship_id=rel_id,
                occurrence_id=occ.id,
                evidence_id=occ.evidence_id,
                record_id=occ.record_id,
            )
        )
    return rel


def build_case_correlations_for_run(
    db: Session,
    *,
    case_id: UUID,
    analysis_run_id: UUID,
) -> None:
    """
    Build deterministic cross-source correlations and entity-to-evidence links for a run.

    Rules enforced:
    - Strictly scoped to the given case_id and analysis_run_id.
    - Matches identical normalized values within the same entity_type only.
    - Emits APPEARS_IN_EVIDENCE links for every (entity, evidence) pair.
    - Emits CROSS_SOURCE_EXACT_MATCH when an entity spans >= 2 distinct evidence files.
    """
    _ensure_correlation_rules(db)

    case_id_str = str(case_id)
    run_id_str = str(analysis_run_id)

    # Idempotency guard if called twice for the same run_id
    existing_keys = set(
        db.scalars(
            select(Relationship.dedup_key).where(
                Relationship.analysis_run_id == run_id_str
            )
        ).all()
    )

    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == case_id_str)
    ).all()
    filename_map = {ev.id: ev.original_filename for ev in evidence_rows}

    occ_rows = db.scalars(
        select(EntityOccurrence).where(
            EntityOccurrence.case_id == case_id_str,
            EntityOccurrence.analysis_run_id == run_id_str,
        )
    ).all()

    if not occ_rows:
        db.commit()
        return

    entity_rows = db.scalars(
        select(Entity).where(Entity.case_id == case_id_str)
    ).all()
    entity_map = {ent.id: ent for ent in entity_rows}

    occs_by_entity: dict[str, list[EntityOccurrence]] = defaultdict(list)
    for occ in occ_rows:
        occs_by_entity[occ.entity_id].append(occ)

    for entity_id, occs in occs_by_entity.items():
        entity = entity_map.get(entity_id)
        if entity is None or entity.entity_type not in SUPPORTED_ENTITY_TYPES:
            continue

        occs_sorted = sorted(
            occs,
            key=lambda o: (filename_map.get(o.evidence_id, ""), o.record_locator),
        )

        # 1. Entity-to-Evidence provenance links (always created per file for graph)
        occs_by_evidence: dict[str, list[EntityOccurrence]] = defaultdict(list)
        for occ in occs_sorted:
            occs_by_evidence[occ.evidence_id].append(occ)

        for evidence_id, ev_occs in occs_by_evidence.items():
            link_key = f"APPEARS_IN_EVIDENCE:{entity_id}:{evidence_id}"
            if link_key in existing_keys:
                continue
            existing_keys.add(link_key)
            fname = filename_map.get(evidence_id, "unknown")
            _insert_relationship_with_refs(
                db,
                case_id=case_id_str,
                analysis_run_id=run_id_str,
                source_entity_id=entity_id,
                target_entity_id=None,
                target_evidence_id=evidence_id,
                relationship_type="APPEARS_IN_EVIDENCE",
                rule_id=RULE_ENTITY_EVIDENCE_LINK,
                dedup_key=link_key,
                explanation=(
                    f"{entity.entity_type} '{entity.normalized_value}' appears in "
                    f"'{fname}' across {len(ev_occs)} occurrence record(s)."
                ),
                source_file_count=1,
                occs=ev_occs,
                filename_map=filename_map,
            )

        # 2. Cross-Source Exact Normalized Match (requires >= 2 distinct evidence files)
        distinct_ev_ids = sorted(occs_by_evidence.keys())
        if len(distinct_ev_ids) >= 2:
            corr_key = f"CROSS_SOURCE_EXACT_MATCH:{entity_id}"
            if corr_key in existing_keys:
                continue
            existing_keys.add(corr_key)
            distinct_filenames = sorted(
                {filename_map.get(ev_id, "unknown") for ev_id in distinct_ev_ids}
            )
            _insert_relationship_with_refs(
                db,
                case_id=case_id_str,
                analysis_run_id=run_id_str,
                source_entity_id=entity_id,
                target_entity_id=None,
                target_evidence_id=None,
                relationship_type="CROSS_SOURCE_EXACT_MATCH",
                rule_id=RULE_CROSS_SOURCE_EXACT,
                dedup_key=corr_key,
                explanation=(
                    f"Exact normalized match for {entity.entity_type} "
                    f"'{entity.normalized_value}' across {len(distinct_filenames)} "
                    f"evidence files ({', '.join(distinct_filenames)}) in "
                    f"{len(occs_sorted)} occurrence record(s)."
                ),
                source_file_count=len(distinct_ev_ids),
                occs=occs_sorted,
                filename_map=filename_map,
            )

    db.commit()


def _serialize_correlation(
    rel: Relationship,
    entity: Entity,
    filename_map: dict[str, str],
) -> CorrelationResponse:
    refs = [SourceRecordReference(**r) for r in (rel.source_record_references or [])]
    original_values = sorted({r.original_value for r in refs} or {entity.original_value})
    supporting_filenames = sorted(
        {filename_map.get(ev_id, "unknown") for ev_id in (rel.supporting_evidence_ids or [])}
    )

    return CorrelationResponse(
        relationship_id=UUID(rel.id),
        case_id=UUID(rel.case_id),
        analysis_run_id=UUID(rel.analysis_run_id),
        source_entity_id=UUID(rel.source_entity_id),
        target_entity_id=UUID(rel.target_entity_id) if rel.target_entity_id else None,
        entity_type=entity.entity_type,
        normalized_value=entity.normalized_value,
        original_values=original_values,
        relationship_type=rel.relationship_type,
        rule_id=rel.rule_id,
        explanation=rel.explanation,
        source_file_count=rel.source_file_count,
        occurrence_count=rel.occurrence_count,
        supporting_occurrence_ids=[UUID(x) for x in (rel.supporting_occurrence_ids or [])],
        supporting_evidence_ids=[UUID(x) for x in (rel.supporting_evidence_ids or [])],
        supporting_filenames=supporting_filenames,
        source_record_references=refs,
        created_at=rel.created_at,
    )


def _fetch_filtered_correlations(
    db: Session,
    *,
    case_id: UUID,
    entity_type: Optional[str] = None,
    source_file: Optional[str] = None,
    search: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
) -> tuple[Optional[str], list[CorrelationResponse], dict[str, str]]:
    case_id_str = str(case_id)
    target_run_id = _resolve_target_run_id(
        db,
        case_id=case_id_str,
        requested_run_id=analysis_run_id,
    )
    if target_run_id is None:
        return None, [], {}

    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == case_id_str)
    ).all()
    filename_map = {ev.id: ev.original_filename for ev in evidence_rows}

    entity_rows = db.scalars(
        select(Entity).where(Entity.case_id == case_id_str)
    ).all()
    entity_map = {ent.id: ent for ent in entity_rows}

    rel_rows = db.scalars(
        select(Relationship).where(
            Relationship.case_id == case_id_str,
            Relationship.analysis_run_id == target_run_id,
            Relationship.relationship_type == "CROSS_SOURCE_EXACT_MATCH",
        )
    ).all()

    type_filter = entity_type.strip().upper() if entity_type and entity_type.strip() else None
    file_filter = source_file.strip().lower() if source_file and source_file.strip() else None
    search_term = search.strip().lower() if search and search.strip() else None

    items: list[CorrelationResponse] = []
    for rel in rel_rows:
        ent = entity_map.get(rel.source_entity_id)
        if ent is None:
            continue
        if type_filter and ent.entity_type != type_filter:
            continue

        serialized = _serialize_correlation(rel, ent, filename_map)

        if file_filter:
            if not any(file_filter in fn.lower() for fn in serialized.supporting_filenames):
                continue

        if search_term:
            matches = (
                search_term in serialized.normalized_value.lower()
                or any(search_term in ov.lower() for ov in serialized.original_values)
                or search_term in serialized.explanation.lower()
                or any(search_term in fn.lower() for fn in serialized.supporting_filenames)
            )
            if not matches:
                continue

        items.append(serialized)

    return target_run_id, items, filename_map


def list_case_correlations(
    db: Session,
    *,
    case_id: UUID,
    entity_type: Optional[str] = None,
    source_file: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "source_file_count",
    sort_order: str = "desc",
    analysis_run_id: Optional[UUID] = None,
) -> CorrelationListResponse:
    """List cross-source entity correlations for a case with filtering and sorting."""
    _ensure_case_exists(db, case_id)

    target_run_id, items, _ = _fetch_filtered_correlations(
        db,
        case_id=case_id,
        entity_type=entity_type,
        source_file=source_file,
        search=search,
        analysis_run_id=analysis_run_id,
    )

    reverse = sort_order.lower() != "asc"
    if sort_by == "occurrence_count":
        items.sort(key=lambda c: (c.occurrence_count, c.source_file_count, c.normalized_value), reverse=reverse)
    elif sort_by == "entity_type":
        items.sort(key=lambda c: (c.entity_type, c.normalized_value), reverse=reverse)
    elif sort_by == "normalized_value":
        items.sort(key=lambda c: c.normalized_value.lower(), reverse=reverse)
    else:
        items.sort(key=lambda c: (c.source_file_count, c.occurrence_count, c.normalized_value), reverse=reverse)

    return CorrelationListResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id) if target_run_id else None,
        items=items,
        total=len(items),
    )


def get_correlation_summary(
    db: Session,
    *,
    case_id: UUID,
    entity_type: Optional[str] = None,
    source_file: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
) -> CorrelationSummaryResponse:
    """Return aggregated cross-source correlation metrics and rule definitions."""
    _ensure_case_exists(db, case_id)

    target_run_id, items, _ = _fetch_filtered_correlations(
        db,
        case_id=case_id,
        entity_type=entity_type,
        source_file=source_file,
        analysis_run_id=analysis_run_id,
    )

    link_count = 0
    if target_run_id:
        link_count = len(
            db.scalars(
                select(Relationship.id).where(
                    Relationship.case_id == str(case_id),
                    Relationship.analysis_run_id == target_run_id,
                    Relationship.relationship_type == "APPEARS_IN_EVIDENCE",
                )
            ).all()
        )

    by_type: dict[str, int] = defaultdict(int)
    distinct_files: set[str] = set()
    total_supporting_occs = 0
    for item in items:
        by_type[item.entity_type] += 1
        total_supporting_occs += item.occurrence_count
        for fn in item.supporting_filenames:
            distinct_files.add(fn)

    rules = [
        CorrelationRuleSummary(
            id=r.id,
            name=r.name,
            description=r.description,
            relationship_type=r.relationship_type,
        )
        for r in db.scalars(select(CorrelationRule).where(CorrelationRule.is_active.is_(True))).all()
    ]

    return CorrelationSummaryResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id) if target_run_id else None,
        total_correlated_entities=len(items),
        total_relationships=len(items),
        total_entity_evidence_links=link_count,
        total_supporting_occurrences=total_supporting_occs,
        distinct_source_files_involved=len(distinct_files),
        by_entity_type=dict(sorted(by_type.items())),
        rules_applied=rules,
    )


def get_related_entities(
    db: Session,
    *,
    case_id: UUID,
    entity_id: UUID,
    entity_type: Optional[str] = None,
    source_file: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
) -> RelatedEntitiesResponse:
    """Return an entity's cross-source correlation, evidence links, and file co-occurrences."""
    _ensure_case_exists(db, case_id)
    case_id_str = str(case_id)
    entity_id_str = str(entity_id)

    target_entity = db.get(Entity, entity_id_str)
    if target_entity is None or target_entity.case_id != case_id_str:
        raise NotFoundError(f"Entity '{entity_id}' was not found in case '{case_id}'.")

    target_run_id = _resolve_target_run_id(
        db,
        case_id=case_id_str,
        requested_run_id=analysis_run_id,
    )
    if target_run_id is None:
        return RelatedEntitiesResponse(
            case_id=case_id,
            analysis_run_id=None,
            entity_id=entity_id,
            entity_type=target_entity.entity_type,
            normalized_value=target_entity.normalized_value,
            original_value=target_entity.original_value,
        )

    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == case_id_str)
    ).all()
    filename_map = {ev.id: ev.original_filename for ev in evidence_rows}

    rel_rows = db.scalars(
        select(Relationship).where(
            Relationship.case_id == case_id_str,
            Relationship.analysis_run_id == target_run_id,
            Relationship.source_entity_id == entity_id_str,
        )
    ).all()

    cross_source_corr: Optional[CorrelationResponse] = None
    evidence_links: list[EntityEvidenceLinkResponse] = []
    file_filter = source_file.strip().lower() if source_file and source_file.strip() else None

    target_evidence_ids: set[str] = set()
    for rel in rel_rows:
        if rel.relationship_type == "CROSS_SOURCE_EXACT_MATCH":
            cross_source_corr = _serialize_correlation(rel, target_entity, filename_map)
        elif rel.relationship_type == "APPEARS_IN_EVIDENCE" and rel.target_evidence_id:
            fname = filename_map.get(rel.target_evidence_id, "unknown")
            if file_filter and file_filter not in fname.lower():
                continue
            target_evidence_ids.add(rel.target_evidence_id)
            evidence_links.append(
                EntityEvidenceLinkResponse(
                    relationship_id=UUID(rel.id),
                    entity_id=UUID(rel.source_entity_id),
                    evidence_id=UUID(rel.target_evidence_id),
                    original_filename=fname,
                    occurrence_count=rel.occurrence_count,
                    explanation=rel.explanation,
                    supporting_occurrence_ids=[
                        UUID(x) for x in (rel.supporting_occurrence_ids or [])
                    ],
                    source_record_references=[
                        SourceRecordReference(**r)
                        for r in (rel.source_record_references or [])
                    ],
                )
            )

    # Identify other entities in the same case sharing any of the target's evidence files
    related_entities: list[CoOccurringEntityResponse] = []
    if target_evidence_ids:
        other_links = db.scalars(
            select(Relationship).where(
                Relationship.case_id == case_id_str,
                Relationship.analysis_run_id == target_run_id,
                Relationship.relationship_type == "APPEARS_IN_EVIDENCE",
                Relationship.source_entity_id != entity_id_str,
                Relationship.target_evidence_id.in_(list(target_evidence_ids)),
            )
        ).all()

        shared_by_other: dict[str, set[str]] = defaultdict(set)
        for link in other_links:
            if link.target_evidence_id:
                shared_by_other[link.source_entity_id].add(link.target_evidence_id)

        if shared_by_other:
            other_entities = db.scalars(
                select(Entity).where(
                    Entity.case_id == case_id_str,
                    Entity.id.in_(list(shared_by_other.keys())),
                )
            ).all()
            type_filter = entity_type.strip().upper() if entity_type and entity_type.strip() else None

            for other in other_entities:
                if type_filter and other.entity_type != type_filter:
                    continue
                shared_ev_ids = sorted(shared_by_other[other.id])
                shared_fnames = sorted(
                    {filename_map.get(ev_id, "unknown") for ev_id in shared_ev_ids}
                )
                related_entities.append(
                    CoOccurringEntityResponse(
                        entity_id=UUID(other.id),
                        entity_type=other.entity_type,
                        normalized_value=other.normalized_value,
                        original_value=other.original_value,
                        shared_evidence_ids=[UUID(ev_id) for ev_id in shared_ev_ids],
                        shared_filenames=shared_fnames,
                        relationship_type="CO_OCCURS_IN_EVIDENCE",
                        explanation=(
                            f"{other.entity_type} '{other.normalized_value}' co-occurs in "
                            f"{len(shared_fnames)} shared evidence file(s): {', '.join(shared_fnames)}."
                        ),
                    )
                )

            related_entities.sort(
                key=lambda r: (-len(r.shared_evidence_ids), r.entity_type, r.normalized_value)
            )

    return RelatedEntitiesResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id),
        entity_id=entity_id,
        entity_type=target_entity.entity_type,
        normalized_value=target_entity.normalized_value,
        original_value=target_entity.original_value,
        cross_source_correlation=cross_source_corr,
        evidence_links=evidence_links,
        related_entities=related_entities,
    )
