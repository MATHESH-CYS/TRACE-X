from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.graph_report import (
    GraphResponse,
    ReportGenerateRequest,
    ReportOverviewResponse,
    ReportPreviewResponse,
)
from app.services import graph_service, report_service

router = APIRouter(tags=["Graph & Reports"])


@router.get(
    "/cases/{case_id}/graph",
    response_model=GraphResponse,
    summary="Build NetworkX relationship graph for a case",
)
def get_case_graph(
    case_id: UUID,
    node_types: Optional[str] = Query(
        default=None,
        description="Comma-separated node types: EVIDENCE_FILE,EMAIL,PHONE,IP,URL,TRANSACTION_ID",
    ),
    search: Optional[str] = Query(default=None),
    max_nodes: int = Query(default=150, ge=10, le=500),
    analysis_run_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
) -> GraphResponse:
    """Return traceable NetworkX nodes and edges for React Flow rendering."""
    parsed_types = [t.strip() for t in node_types.split(",") if t.strip()] if node_types else None
    return graph_service.build_case_graph(
        db,
        case_id=case_id,
        node_types=parsed_types,
        search=search,
        max_nodes=max_nodes,
        analysis_run_id=analysis_run_id,
    )


@router.get(
    "/cases/{case_id}/report",
    response_model=ReportOverviewResponse,
    summary="Get report generation status/metadata or download latest PDF",
)
def get_case_report(
    case_id: UUID,
    download: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Return report archive overview, or stream latest generated PDF when download=true."""
    if download:
        record, pdf_bytes = report_service.get_latest_report_pdf(
            db,
            case_id=case_id,
            settings=settings,
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{record.filename}"',
                "X-Report-Id": str(record.report_id),
                "X-Report-SHA256": record.sha256_hash,
            },
        )
    return report_service.get_case_report_overview(db, case_id=case_id)


@router.get(
    "/cases/{case_id}/report/preview",
    response_model=ReportPreviewResponse,
    summary="Preview structured forensic investigation report data",
)
def preview_case_report(
    case_id: UUID,
    analyst_notes: Optional[str] = Query(default=None),
    analysis_run_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
) -> ReportPreviewResponse:
    """Assemble live case, evidence, entity, correlation, timeline, finding, and graph report preview."""
    return report_service.build_report_preview(
        db,
        case_id=case_id,
        analyst_notes=analyst_notes,
        analysis_run_id=analysis_run_id,
    )


@router.post(
    "/cases/{case_id}/report/generate",
    summary="Generate and download a traceable PDF investigation report",
)
def generate_case_report(
    case_id: UUID,
    payload: Optional[ReportGenerateRequest] = Body(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Generate a ReportLab PDF investigation report and return it as a downloadable file."""
    record, pdf_bytes = report_service.generate_and_store_report(
        db,
        case_id=case_id,
        settings=settings,
        analyst_notes=payload.analyst_notes if payload else None,
        analysis_run_id=payload.analysis_run_id if payload else None,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{record.filename}"',
            "X-Report-Id": str(record.report_id),
            "X-Report-SHA256": record.sha256_hash,
        },
    )
