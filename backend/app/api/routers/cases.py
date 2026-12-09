from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.case import CaseCreate, CaseListResponse, CaseResponse
from app.services import case_service

router = APIRouter(prefix="/cases", tags=["Cases"])


@router.get("", response_model=CaseListResponse, summary="List investigation cases")
def list_cases(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> CaseListResponse:
    """Return all investigation cases with optional status and keyword filtering."""
    return case_service.list_cases(db, status=status_filter, search=search)


@router.post(
    "",
    response_model=CaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new investigation case",
)
def create_case(
    payload: CaseCreate,
    db: Session = Depends(get_db),
) -> CaseResponse:
    """Create and persist a new investigation case."""
    return case_service.create_case(db, payload)


@router.get("/{case_id}", response_model=CaseResponse, summary="Get investigation case by UUID")
def get_case(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> CaseResponse:
    """Retrieve a single investigation case by its UUID identifier."""
    return case_service.get_case_by_id(db, case_id)
