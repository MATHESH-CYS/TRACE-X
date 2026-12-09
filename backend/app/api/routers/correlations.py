from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.correlation import (
    CorrelationListResponse,
    CorrelationSummaryResponse,
    RelatedEntitiesResponse,
)
from app.services import correlation_service

router = APIRouter(tags=["Correlations"])


@router.get(
    "/cases/{case_id}/correlations",
    response_model=CorrelationListResponse,
    summary="List explainable cross-source entity correlations for a case",
)
def list_case_correlations(
    case_id: UUID,
    entity_type: Optional[str] = Query(default=None),
    source_file: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="source_file_count"),
    sort_order: str = Query(default="desc"),
    analysis_run_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
) -> CorrelationListResponse:
    """Return cross-source correlations scoped to the case and analysis run."""
    return correlation_service.list_case_correlations(
        db,
        case_id=case_id,
        entity_type=entity_type,
        source_file=source_file,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        analysis_run_id=analysis_run_id,
    )


@router.get(
    "/cases/{case_id}/correlations/summary",
    response_model=CorrelationSummaryResponse,
    summary="Get aggregated cross-source correlation summary for a case",
)
def get_correlation_summary(
    case_id: UUID,
    entity_type: Optional[str] = Query(default=None),
    source_file: Optional[str] = Query(default=None),
    analysis_run_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
) -> CorrelationSummaryResponse:
    """Return summary counts and active correlation rules for a case."""
    return correlation_service.get_correlation_summary(
        db,
        case_id=case_id,
        entity_type=entity_type,
        source_file=source_file,
        analysis_run_id=analysis_run_id,
    )


@router.get(
    "/cases/{case_id}/entities/{entity_id}/related",
    response_model=RelatedEntitiesResponse,
    summary="Get related evidence links and co-occurring entities for an entity",
)
def get_related_entities(
    case_id: UUID,
    entity_id: UUID,
    entity_type: Optional[str] = Query(default=None),
    source_file: Optional[str] = Query(default=None),
    analysis_run_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
) -> RelatedEntitiesResponse:
    """Return cross-source correlation, evidence links, and co-occurring entities."""
    return correlation_service.get_related_entities(
        db,
        case_id=case_id,
        entity_id=entity_id,
        entity_type=entity_type,
        source_file=source_file,
        analysis_run_id=analysis_run_id,
    )
