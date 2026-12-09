from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.evidence import (
    EvidenceBatchUploadResponse,
    EvidenceIntegrityResponse,
    EvidenceListResponse,
    EvidenceResponse,
)
from app.services import evidence_service

router = APIRouter(tags=["Evidence"])


@router.post(
    "/cases/{case_id}/evidence",
    response_model=EvidenceBatchUploadResponse,
    summary="Upload one or more evidence files to a case",
)
def upload_case_evidence(
    case_id: UUID,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvidenceBatchUploadResponse:
    """Validate, store, hash (SHA-256), and catalog uploaded evidence files."""
    return evidence_service.upload_case_evidence(
        db,
        case_id=case_id,
        files=files,
        settings=settings,
    )


@router.get(
    "/cases/{case_id}/evidence",
    response_model=EvidenceListResponse,
    summary="List evidence items for a case",
)
def list_case_evidence(
    case_id: UUID,
    file_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> EvidenceListResponse:
    """Retrieve stored evidence metadata for a case with optional file type filter."""
    return evidence_service.list_case_evidence(
        db,
        case_id=case_id,
        file_type=file_type,
    )


@router.get(
    "/evidence/{evidence_id}",
    response_model=EvidenceResponse,
    summary="Get evidence metadata by UUID",
)
def get_evidence(
    evidence_id: UUID,
    db: Session = Depends(get_db),
) -> EvidenceResponse:
    """Fetch stored metadata and provenance for a single evidence item."""
    return evidence_service.get_evidence_by_id(db, evidence_id)


@router.get(
    "/evidence/{evidence_id}/integrity",
    response_model=EvidenceIntegrityResponse,
    summary="Verify stored evidence SHA-256 integrity",
)
def check_evidence_integrity(
    evidence_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvidenceIntegrityResponse:
    """Recompute SHA-256 on the stored evidence file and compare with recorded digest."""
    return evidence_service.verify_evidence_integrity(
        db,
        evidence_id=evidence_id,
        settings=settings,
    )
