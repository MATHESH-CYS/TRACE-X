from collections import defaultdict
from typing import Optional
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.models.case import Case
from app.models.evidence import EvidenceItem
from app.schemas.evidence import (
    EvidenceBatchUploadResponse,
    EvidenceFileUploadResult,
    EvidenceIntegrityResponse,
    EvidenceListResponse,
    EvidenceResponse,
)
from app.services.evidence_storage_service import (
    remove_evidence_file,
    resolve_evidence_path,
    store_evidence_bytes,
)
from app.services.hashing_service import calculate_sha256_file
from app.services.upload_validation_service import (
    EvidenceValidationError,
    validate_upload_file,
)
from app.utils.datetime_utils import generate_uuid, utc_now


def _ensure_case_exists(db: Session, case_id: UUID) -> Case:
    case = db.get(Case, str(case_id))
    if case is None:
        raise NotFoundError(f"Case '{case_id}' was not found.")
    return case


def _find_matching_hash_ids(
    db: Session,
    *,
    case_id: str,
    sha256_hash: str,
    exclude_id: Optional[str] = None,
) -> list[UUID]:
    stmt = select(EvidenceItem.id).where(
        EvidenceItem.case_id == case_id,
        EvidenceItem.sha256_hash == sha256_hash,
    )
    if exclude_id is not None:
        stmt = stmt.where(EvidenceItem.id != exclude_id)
    return [UUID(row_id) for row_id in db.scalars(stmt).all()]


def _serialize_evidence(
    record: EvidenceItem,
    duplicate_of_ids: list[UUID],
) -> EvidenceResponse:
    return EvidenceResponse(
        id=UUID(record.id),
        case_id=UUID(record.case_id),
        original_filename=record.original_filename,
        stored_filename=record.stored_filename,
        storage_path=record.storage_path,
        file_type=record.file_type,
        mime_type=record.mime_type,
        file_size=record.file_size,
        sha256_hash=record.sha256_hash,
        processing_status=record.processing_status,
        is_duplicate_hash=record.is_duplicate_hash or len(duplicate_of_ids) > 0,
        duplicate_of_ids=duplicate_of_ids,
        uploaded_at=record.uploaded_at,
    )


def upload_case_evidence(
    db: Session,
    *,
    case_id: UUID,
    files: list[UploadFile],
    settings: Settings,
) -> EvidenceBatchUploadResponse:
    """Validate, store, hash, and catalog multiple evidence files for a case."""
    _ensure_case_exists(db, case_id)

    if not files:
        raise AppError("No evidence files were provided.", code="NO_FILES")

    if len(files) > settings.MAX_UPLOAD_FILES_PER_REQUEST:
        raise AppError(
            f"Too many files in a single upload (max {settings.MAX_UPLOAD_FILES_PER_REQUEST}).",
            code="TOO_MANY_FILES",
        )

    results: list[EvidenceFileUploadResult] = []
    uploaded_count = 0
    failed_count = 0

    for upload in files:
        display_name = (upload.filename or "unnamed_file").strip() or "unnamed_file"
        relative_path: Optional[str] = None
        try:
            validated = validate_upload_file(upload, settings)
            evidence_id = generate_uuid()

            stored_filename, relative_path = store_evidence_bytes(
                settings=settings,
                case_id=case_id,
                evidence_id=evidence_id,
                extension=validated.extension,
                content=validated.content,
            )

            stored_file_path = resolve_evidence_path(settings, relative_path)
            sha256_hash = calculate_sha256_file(stored_file_path)

            existing_matches = _find_matching_hash_ids(
                db,
                case_id=str(case_id),
                sha256_hash=sha256_hash,
            )
            duplicate_detected = len(existing_matches) > 0

            record = EvidenceItem(
                id=evidence_id,
                case_id=str(case_id),
                original_filename=validated.original_filename,
                stored_filename=stored_filename,
                storage_path=relative_path,
                file_type=validated.extension,
                mime_type=validated.mime_type,
                file_size=len(validated.content),
                sha256_hash=sha256_hash,
                processing_status="stored",
                is_duplicate_hash=duplicate_detected,
                uploaded_at=utc_now(),
            )
            db.add(record)
            db.commit()
            db.refresh(record)

            serialized = _serialize_evidence(record, existing_matches)
            status_message = (
                "Stored with duplicate SHA-256 detected in this case."
                if duplicate_detected
                else "Evidence stored and SHA-256 verified."
            )
            results.append(
                EvidenceFileUploadResult(
                    filename=validated.original_filename,
                    status="uploaded",
                    message=status_message,
                    duplicate_detected=duplicate_detected,
                    matching_evidence_ids=existing_matches,
                    evidence=serialized,
                )
            )
            uploaded_count += 1
        except EvidenceValidationError as exc:
            failed_count += 1
            results.append(
                EvidenceFileUploadResult(
                    filename=display_name,
                    status="failed",
                    error_code=exc.code,
                    message=exc.message,
                )
            )
        except Exception:
            db.rollback()
            if relative_path:
                remove_evidence_file(settings, relative_path)
            failed_count += 1
            results.append(
                EvidenceFileUploadResult(
                    filename=display_name,
                    status="failed",
                    error_code="STORAGE_ERROR",
                    message="Failed to persist evidence file safely.",
                )
            )
        finally:
            try:
                upload.file.close()
            except Exception:
                pass

    return EvidenceBatchUploadResponse(
        case_id=case_id,
        total_files=len(files),
        uploaded_count=uploaded_count,
        failed_count=failed_count,
        results=results,
    )


def list_case_evidence(
    db: Session,
    *,
    case_id: UUID,
    file_type: Optional[str] = None,
) -> EvidenceListResponse:
    """List all evidence items for a case, preserving duplicate-hash cross-references."""
    _ensure_case_exists(db, case_id)

    all_case_records = db.scalars(
        select(EvidenceItem)
        .where(EvidenceItem.case_id == str(case_id))
        .order_by(EvidenceItem.uploaded_at.desc())
    ).all()

    hash_groups: dict[str, list[UUID]] = defaultdict(list)
    for item in all_case_records:
        hash_groups[item.sha256_hash].append(UUID(item.id))

    normalized_filter = file_type.lower().lstrip(".") if file_type else None
    filtered_records = (
        [item for item in all_case_records if item.file_type == normalized_filter]
        if normalized_filter
        else all_case_records
    )

    items = [
        _serialize_evidence(
            item,
            [sibling for sibling in hash_groups[item.sha256_hash] if str(sibling) != item.id],
        )
        for item in filtered_records
    ]
    return EvidenceListResponse(items=items, total=len(items))


def get_evidence_by_id(db: Session, evidence_id: UUID) -> EvidenceResponse:
    """Fetch a single evidence record by UUID or raise NotFoundError."""
    record = db.get(EvidenceItem, str(evidence_id))
    if record is None:
        raise NotFoundError(f"Evidence item '{evidence_id}' was not found.")

    sibling_ids = _find_matching_hash_ids(
        db,
        case_id=record.case_id,
        sha256_hash=record.sha256_hash,
        exclude_id=record.id,
    )
    return _serialize_evidence(record, sibling_ids)


def verify_evidence_integrity(
    db: Session,
    *,
    evidence_id: UUID,
    settings: Settings,
) -> EvidenceIntegrityResponse:
    """Recompute SHA-256 of the stored file on disk without modifying it."""
    record = db.get(EvidenceItem, str(evidence_id))
    if record is None:
        raise NotFoundError(f"Evidence item '{evidence_id}' was not found.")

    checked_at = utc_now()
    try:
        file_path = resolve_evidence_path(settings, record.storage_path)
    except ValueError:
        return EvidenceIntegrityResponse(
            evidence_id=UUID(record.id),
            case_id=UUID(record.case_id),
            original_filename=record.original_filename,
            recorded_sha256=record.sha256_hash,
            computed_sha256=None,
            file_exists=False,
            integrity_status="missing",
            recorded_size=record.file_size,
            actual_size=None,
            checked_at=checked_at,
        )

    if not file_path.exists() or not file_path.is_file():
        return EvidenceIntegrityResponse(
            evidence_id=UUID(record.id),
            case_id=UUID(record.case_id),
            original_filename=record.original_filename,
            recorded_sha256=record.sha256_hash,
            computed_sha256=None,
            file_exists=False,
            integrity_status="missing",
            recorded_size=record.file_size,
            actual_size=None,
            checked_at=checked_at,
        )

    actual_size = file_path.stat().st_size
    computed_sha256 = calculate_sha256_file(file_path)
    is_match = computed_sha256 == record.sha256_hash and actual_size == record.file_size

    return EvidenceIntegrityResponse(
        evidence_id=UUID(record.id),
        case_id=UUID(record.case_id),
        original_filename=record.original_filename,
        recorded_sha256=record.sha256_hash,
        computed_sha256=computed_sha256,
        file_exists=True,
        integrity_status="verified" if is_match else "mismatch",
        recorded_size=record.file_size,
        actual_size=actual_size,
        checked_at=checked_at,
    )
