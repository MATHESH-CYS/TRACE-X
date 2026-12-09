import uuid
from typing import Optional
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.case import Case
from app.schemas.case import CaseCreate, CaseListResponse, CaseResponse
from app.utils.datetime_utils import utc_now


def _generate_case_number() -> str:
    year = utc_now().year
    suffix = uuid.uuid4().hex[:6].upper()
    return f"CT-{year}-{suffix}"


def list_cases(
    db: Session,
    *,
    status: Optional[str] = None,
    search: Optional[str] = None,
) -> CaseListResponse:
    """Fetch cases ordered newest-first with optional status and text filters."""
    stmt = select(Case)

    if status:
        stmt = stmt.where(Case.status == status)

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Case.title.ilike(term),
                Case.case_number.ilike(term),
                Case.lead_investigator.ilike(term),
            )
        )

    stmt = stmt.order_by(Case.created_at.desc())
    records = db.scalars(stmt).all()
    items = [CaseResponse.model_validate(record) for record in records]
    return CaseListResponse(items=items, total=len(items))


def create_case(db: Session, payload: CaseCreate) -> CaseResponse:
    """Persist a new investigation case and return its serialized schema."""
    case_number = payload.case_number or _generate_case_number()

    existing = db.scalar(
        select(Case.id).where(func.lower(Case.case_number) == case_number.lower())
    )
    if existing is not None:
        raise ConflictError(f"Case number '{case_number}' already exists.")

    now = utc_now()
    record = Case(
        case_number=case_number,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        lead_investigator=payload.lead_investigator,
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(f"Case number '{case_number}' already exists.") from exc

    db.refresh(record)
    return CaseResponse.model_validate(record)


def get_case_by_id(db: Session, case_id: UUID) -> CaseResponse:
    """Fetch a single investigation case by UUID or raise NotFoundError."""
    record = db.get(Case, str(case_id))
    if record is None:
        raise NotFoundError(f"Case '{case_id}' was not found.")
    return CaseResponse.model_validate(record)
