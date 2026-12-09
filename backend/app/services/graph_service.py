import math
from collections import defaultdict
from itertools import combinations
from typing import Optional
from uuid import UUID

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.analysis import AnalysisRun, Entity, EntityOccurrence
from app.models.case import Case
from app.models.correlation import Relationship
from app.models.evidence import EvidenceItem
from app.models.timeline_findings import TimelineEvent
from app.schemas.graph_report import (
    GraphEdgeSchema,
    GraphNodeSchema,
    GraphPositionSchema,
    GraphReferenceSchema,
    GraphResponse,
)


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


def build_case_graph(
    db: Session,
    *,
    case_id: UUID,
    node_types: Optional[list[str]] = None,
    search: Optional[str] = None,
    max_nodes: int = 150,
    analysis_run_id: Optional[UUID] = None,
) -> GraphResponse:
    """Construct a NetworkX relationship graph strictly from persisted case artifacts."""
    _ensure_case_exists(db, case_id)
    case_id_str = str(case_id)

    target_run_id = _resolve_target_run_id(
        db,
        case_id=case_id_str,
        requested_run_id=analysis_run_id,
    )

    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == case_id_str)
    ).all()
    if not evidence_rows or target_run_id is None:
        return GraphResponse(
            case_id=case_id,
            analysis_run_id=UUID(target_run_id) if target_run_id else None,
        )

    ev_map = {ev.id: ev for ev in evidence_rows}
    filename_map = {ev.id: ev.original_filename for ev in evidence_rows}

    occ_rows = db.scalars(
        select(EntityOccurrence).where(
            EntityOccurrence.case_id == case_id_str,
            EntityOccurrence.analysis_run_id == target_run_id,
        )
    ).all()
    occs_by_entity: dict[str, list[EntityOccurrence]] = defaultdict(list)
    for occ in occ_rows:
        occs_by_entity[occ.entity_id].append(occ)

    entity_rows = db.scalars(
        select(Entity).where(
            Entity.case_id == case_id_str,
            Entity.id.in_(list(occs_by_entity.keys())),
        )
    ).all() if occs_by_entity else []
    entity_map = {ent.id: ent for ent in entity_rows}

    graph = nx.MultiGraph()

    # 1. Add Evidence File nodes
    for ev in evidence_rows:
        node_id = f"evidence:{ev.id}"
        graph.add_node(
            node_id,
            node_type="EVIDENCE_FILE",
            display_label=ev.original_filename,
            evidence_id=UUID(ev.id),
            entity_id=None,
            metadata={
                "file_type": ev.file_type,
                "file_size": ev.file_size,
                "sha256_hash": ev.sha256_hash,
                "processing_status": ev.processing_status,
            },
            supporting_references=[
                GraphReferenceSchema(
                    evidence_id=UUID(ev.id),
                    original_filename=ev.original_filename,
                    context=f"Uploaded file ({ev.file_type.upper()}, {ev.file_size} bytes)",
                )
            ],
        )

    # 2. Add Entity nodes backed by occurrences in this run
    for ent in entity_rows:
        node_id = f"entity:{ent.id}"
        ent_occs = occs_by_entity.get(ent.id, [])
        refs = [
            GraphReferenceSchema(
                evidence_id=UUID(o.evidence_id),
                original_filename=filename_map.get(o.evidence_id, "unknown"),
                record_id=UUID(o.record_id),
                record_locator=o.record_locator,
                context=o.context,
            )
            for o in ent_occs
        ]
        graph.add_node(
            node_id,
            node_type=ent.entity_type,
            display_label=ent.normalized_value,
            entity_id=UUID(ent.id),
            evidence_id=None,
            metadata={
                "original_value": ent.original_value,
                "occurrence_count": len(ent_occs),
                "source_files": sorted(
                    {filename_map.get(o.evidence_id, "unknown") for o in ent_occs}
                ),
            },
            supporting_references=refs,
        )

    # 3. Add APPEARS_IN edges from persisted APPEARS_IN_EVIDENCE relationships
    rel_rows = db.scalars(
        select(Relationship).where(
            Relationship.case_id == case_id_str,
            Relationship.analysis_run_id == target_run_id,
        )
    ).all()

    for rel in rel_rows:
        if rel.relationship_type == "APPEARS_IN_EVIDENCE" and rel.target_evidence_id:
            src_node = f"entity:{rel.source_entity_id}"
            dst_node = f"evidence:{rel.target_evidence_id}"
            if src_node in graph and dst_node in graph:
                refs = [
                    GraphReferenceSchema(
                        evidence_id=UUID(r["evidence_id"]),
                        original_filename=r["original_filename"],
                        record_id=UUID(r["record_id"]),
                        record_locator=r["record_locator"],
                        context=r.get("context"),
                    )
                    for r in (rel.source_record_references or [])
                ]
                graph.add_edge(
                    src_node,
                    dst_node,
                    key=f"appears:{rel.id}",
                    id=f"edge:{rel.id}",
                    edge_type="APPEARS_IN",
                    explanation=rel.explanation,
                    weight=rel.occurrence_count or 1,
                    supporting_evidence_ids=[
                        UUID(ev_id) for ev_id in (rel.supporting_evidence_ids or [])
                    ],
                    supporting_references=refs,
                )

        elif rel.relationship_type == "CROSS_SOURCE_EXACT_MATCH":
            ev_ids = sorted(rel.supporting_evidence_ids or [])
            ent = entity_map.get(rel.source_entity_id)
            if ent is None or len(ev_ids) < 2:
                continue
            refs_by_ev: dict[str, list[GraphReferenceSchema]] = defaultdict(list)
            for r in (rel.source_record_references or []):
                refs_by_ev[r["evidence_id"]].append(
                    GraphReferenceSchema(
                        evidence_id=UUID(r["evidence_id"]),
                        original_filename=r["original_filename"],
                        record_id=UUID(r["record_id"]),
                        record_locator=r["record_locator"],
                        context=r.get("context"),
                    )
                )
            for ev_a, ev_b in combinations(ev_ids, 2):
                node_a = f"evidence:{ev_a}"
                node_b = f"evidence:{ev_b}"
                if node_a in graph and node_b in graph:
                    pair_refs = refs_by_ev[ev_a] + refs_by_ev[ev_b]
                    graph.add_edge(
                        node_a,
                        node_b,
                        key=f"shares:{ent.id}:{ev_a}:{ev_b}",
                        id=f"shares:{ent.id}:{ev_a}:{ev_b}",
                        edge_type="SHARES_ENTITY",
                        explanation=(
                            f"Files '{filename_map.get(ev_a, ev_a)}' and "
                            f"'{filename_map.get(ev_b, ev_b)}' share {ent.entity_type} "
                            f"'{ent.normalized_value}'."
                        ),
                        weight=len(pair_refs),
                        supporting_evidence_ids=[UUID(ev_a), UUID(ev_b)],
                        supporting_references=pair_refs,
                    )

    # 4. Add ASSOCIATED_THROUGH_RECORD edges where entities co-occur in the exact same record/event
    timeline_events = db.scalars(
        select(TimelineEvent).where(
            TimelineEvent.case_id == case_id_str,
            TimelineEvent.analysis_run_id == target_run_id,
        )
    ).all()

    record_assoc_refs: dict[tuple[str, str], list[GraphReferenceSchema]] = defaultdict(list)
    for ev_row in timeline_events:
        ent_ids = sorted(
            {eid for eid in (ev_row.associated_entity_ids or []) if f"entity:{eid}" in graph}
        )
        if len(ent_ids) < 2:
            continue
        ref = GraphReferenceSchema(
            evidence_id=UUID(ev_row.evidence_id),
            original_filename=ev_row.original_filename,
            record_id=UUID(ev_row.record_id),
            record_locator=ev_row.source_record_locator,
            context=ev_row.description[:300],
        )
        for ent_a, ent_b in combinations(ent_ids, 2):
            record_assoc_refs[(ent_a, ent_b)].append(ref)

    for (ent_a, ent_b), refs in record_assoc_refs.items():
        node_a = f"entity:{ent_a}"
        node_b = f"entity:{ent_b}"
        label_a = entity_map[ent_a].normalized_value
        label_b = entity_map[ent_b].normalized_value
        ev_ids = sorted({str(r.evidence_id) for r in refs})
        graph.add_edge(
            node_a,
            node_b,
            key=f"assoc:{ent_a}:{ent_b}",
            id=f"assoc:{ent_a}:{ent_b}",
            edge_type="ASSOCIATED_THROUGH_RECORD",
            explanation=(
                f"'{label_a}' and '{label_b}' appear together in {len(refs)} source "
                f"record(s) ({', '.join(sorted({r.original_filename for r in refs}))})."
            ),
            weight=len(refs),
            supporting_evidence_ids=[UUID(x) for x in ev_ids],
            supporting_references=refs,
        )

    total_available_nodes = graph.number_of_nodes()
    total_available_edges = graph.number_of_edges()

    # 5. Apply node_type and search filters
    allowed_types = {t.strip().upper() for t in node_types if t.strip()} if node_types else None
    search_term = search.strip().lower() if search and search.strip() else None

    selected_nodes: list[str] = []
    for nid, attrs in graph.nodes(data=True):
        if allowed_types and attrs["node_type"] not in allowed_types:
            continue
        if search_term:
            matches = search_term in attrs["display_label"].lower() or any(
                search_term in (r.original_filename or "").lower()
                or search_term in (r.context or "").lower()
                for r in attrs.get("supporting_references", [])
            )
            if not matches:
                continue
        selected_nodes.append(nid)

    # Prioritize highest-degree nodes if graph exceeds display cap
    truncated = False
    if len(selected_nodes) > max_nodes:
        truncated = True
        selected_nodes.sort(key=lambda nid: (-graph.degree(nid), graph.nodes[nid]["display_label"]))
        selected_nodes = selected_nodes[:max_nodes]

    sub = graph.subgraph(selected_nodes).copy()

    # Deterministic pure-Python 2D layout using NetworkX node types and degrees
    positions: dict[str, tuple[float, float]] = {}
    if sub.number_of_nodes() == 1:
        only_id = next(iter(sub.nodes()))
        positions[only_id] = (360.0, 220.0)
    elif sub.number_of_nodes() > 1:
        evidence_nodes = sorted(
            [nid for nid, attrs in sub.nodes(data=True) if attrs["node_type"] == "EVIDENCE_FILE"],
            key=lambda nid: (-sub.degree(nid), sub.nodes[nid]["display_label"]),
        )
        entity_nodes = sorted(
            [nid for nid, attrs in sub.nodes(data=True) if attrs["node_type"] != "EVIDENCE_FILE"],
            key=lambda nid: (sub.nodes[nid]["node_type"], -sub.degree(nid), sub.nodes[nid]["display_label"]),
        )

        cx, cy = 440.0, 280.0
        if evidence_nodes:
            inner_r = 140.0 if len(evidence_nodes) > 1 else 0.0
            for idx, nid in enumerate(evidence_nodes):
                angle = (2.0 * math.pi * idx) / max(1, len(evidence_nodes))
                positions[nid] = (
                    round(cx + inner_r * math.cos(angle), 2),
                    round(cy + inner_r * math.sin(angle), 2),
                )

        if entity_nodes:
            outer_r = 280.0 if len(entity_nodes) <= 16 else 360.0
            for idx, nid in enumerate(entity_nodes):
                angle = (2.0 * math.pi * idx) / len(entity_nodes)
                positions[nid] = (
                    round(cx + outer_r * math.cos(angle), 2),
                    round(cy + outer_r * math.sin(angle), 2),
                )

    node_type_counts: dict[str, int] = defaultdict(int)
    edge_type_counts: dict[str, int] = defaultdict(int)

    serialized_nodes: list[GraphNodeSchema] = []
    for nid, attrs in sub.nodes(data=True):
        node_type_counts[attrs["node_type"]] += 1
        px, py = positions.get(nid, (100.0, 100.0))
        serialized_nodes.append(
            GraphNodeSchema(
                id=nid,
                node_type=attrs["node_type"],
                display_label=attrs["display_label"],
                entity_id=attrs["entity_id"],
                evidence_id=attrs["evidence_id"],
                degree=int(sub.degree(nid)),
                metadata=attrs.get("metadata", {}),
                position=GraphPositionSchema(x=px, y=py),
                supporting_references=attrs.get("supporting_references", []),
            )
        )

    serialized_edges: list[GraphEdgeSchema] = []
    for u, v, _, attrs in sub.edges(keys=True, data=True):
        edge_type_counts[attrs["edge_type"]] += 1
        serialized_edges.append(
            GraphEdgeSchema(
                id=attrs["id"],
                source=u,
                target=v,
                edge_type=attrs["edge_type"],
                explanation=attrs["explanation"],
                weight=attrs.get("weight", 1),
                supporting_evidence_ids=attrs.get("supporting_evidence_ids", []),
                supporting_references=attrs.get("supporting_references", []),
            )
        )

    return GraphResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id),
        nodes=serialized_nodes,
        edges=serialized_edges,
        node_type_counts=dict(sorted(node_type_counts.items())),
        edge_type_counts=dict(sorted(edge_type_counts.items())),
        total_available_nodes=total_available_nodes,
        total_available_edges=total_available_edges,
        truncated=truncated,
    )
