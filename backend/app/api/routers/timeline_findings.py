from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.timeline_findings import (
    FindingDetailResponse,
    FindingListResponse,
    TimelineListResponse,
)
from app.services import detection_service, timeline_service

router = APIRouter(tags=["Timeline & Findings"])


@router.get(
    "/cases/{case_id}/timeline",
    response_model=TimelineListResponse,
    summary="Get chronologically reconstructed timeline for a case",
)
def get_case_timeline(
    case_id: UUID,
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    source_file: Optional[str] = Query(default=None),
    entity_id: Optional[UUID] = Query(default=None),
    include_uncomparable: bool = Query(default=True),
    sort_order: str = Query(default="asc"),
    analysis_run_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> TimelineListResponse:
    """Return comparable UTC timeline events and flagged uncomparable events."""
    return timeline_service.get_case_timeline(
        db,
        case_id=case_id,
        start_date=start_date,
        end_date=end_date,
        event_type=event_type,
        source_file=source_file,
        entity_id=entity_id,
        include_uncomparable=include_uncomparable,
        sort_order=sort_order,
        analysis_run_id=analysis_run_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/cases/{case_id}/events",
    response_model=TimelineListResponse,
    summary="List all extracted events (including ambiguous/missing timestamps)",
)
def list_case_events(
    case_id: UUID,
    timestamp_quality: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    source_file: Optional[str] = Query(default=None),
    entity_id: Optional[UUID] = Query(default=None),
    analysis_run_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> TimelineListResponse:
    """Return all parsed events with timestamp quality classifications."""
    return timeline_service.list_case_events(
        db,
        case_id=case_id,
        timestamp_quality=timestamp_quality,
        start_date=start_date,
        end_date=end_date,
        event_type=event_type,
        source_file=source_file,
        entity_id=entity_id,
        analysis_run_id=analysis_run_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/cases/{case_id}/findings",
    response_model=FindingListResponse,
    summary="List suspicious-pattern and correlation findings for a case",
)
def list_case_findings(
    case_id: UUID,
    severity: Optional[str] = Query(default=None),
    rule_id: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    analysis_run_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> FindingListResponse:
    """Return rule-based findings, severity counts, and transparent 0-100 risk score breakdown."""
    return detection_service.list_case_findings(
        db,
        case_id=case_id,
        severity=severity,
        rule_id=rule_id,
        review_status=review_status,
        search=search,
        analysis_run_id=analysis_run_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/cases/{case_id}/findings/{finding_id}",
    response_model=FindingDetailResponse,
    summary="Get finding details and supporting evidence references",
)
def get_case_finding(
    case_id: UUID,
    finding_id: UUID,
    db: Session = Depends(get_db),
) -> FindingDetailResponse:
    """Retrieve a single finding with full rule definition and provenance references."""
    return detection_service.get_case_finding(
        db,
        case_id=case_id,
        finding_id=finding_id,
    )
