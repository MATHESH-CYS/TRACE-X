import json
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any, Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.datasets.registry import get_dataset_processor_registry
from app.models.research import DatasetManifestRecord, ResearchNormalizedRecord
from app.schemas.research import (
    DatasetListResponse,
    DatasetManifestResponse,
    DatasetProcessResponse,
    DatasetRecordsListResponse,
    ResearchRecordResponse,
)
from app.services.hashing_service import calculate_sha256_file

ISOLATION_NOTICE = (
    "Research and synthetic dataset records are stored exclusively in isolated "
    "research_* tables and under datasets/. They are never mixed with operational "
    "investigator cases or case evidence_items."
)


def resolve_datasets_root(settings: Settings) -> Path:
    """Resolve datasets root cleanly regardless of process working directory."""
    raw_setting = Path(settings.DATASETS_DIR)
    if raw_setting.is_absolute():
        return raw_setting.resolve()

    cwd_candidate = (Path.cwd() / raw_setting).resolve()
    if (cwd_candidate / "manifests").exists():
        return cwd_candidate

    repo_root = Path(__file__).resolve().parents[3]
    repo_candidate = (repo_root / "datasets").resolve()
    if (repo_candidate / "manifests").exists():
        return repo_candidate

    return cwd_candidate


def _resolve_repo_relative_path(datasets_root: Path, rel_path: str) -> Path:
    """Resolve a manifest-supplied relative path safely inside the project tree."""
    if not rel_path or Path(rel_path).is_absolute():
        raise AppError(
            f"Unsafe or missing dataset file reference: {rel_path!r}",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
        )

    base_root = datasets_root.parent.resolve()
    candidate = (base_root / rel_path).resolve()
    try:
        candidate.relative_to(datasets_root.resolve())
    except ValueError as exc:
        raise AppError(
            "Dataset path traversal rejected outside datasets directory.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
        ) from exc
    return candidate


def _parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _load_manifest_files(datasets_root: Path) -> list[dict[str, Any]]:
    manifests_dir = datasets_root / "manifests"
    if not manifests_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(manifests_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        items.append(payload)
    return items


def _to_manifest_response(
    record: DatasetManifestRecord,
    raw_meta: dict[str, Any],
    datasets_root: Path,
) -> DatasetManifestResponse:
    raw_rel = raw_meta.get("raw_relative_path", "")
    sample_rel = raw_meta.get("sample_relative_path", "")
    raw_exists = False
    sample_exists = False
    if raw_rel:
        try:
            raw_exists = _resolve_repo_relative_path(datasets_root, raw_rel).is_file()
        except AppError:
            raw_exists = False
    if sample_rel:
        try:
            sample_exists = _resolve_repo_relative_path(datasets_root, sample_rel).is_file()
        except AppError:
            sample_exists = False

    return DatasetManifestResponse(
        dataset_id=record.dataset_id,
        dataset_name=record.dataset_name,
        original_source=record.original_source,
        download_date=record.download_date,
        dataset_version=record.dataset_version,
        license_or_usage_terms=record.license_or_usage_terms,
        sha256_checksum=record.sha256_checksum,
        original_file_size=record.original_file_size,
        selected_subset=record.selected_subset,
        processing_status=record.processing_status,
        preprocessing_version=record.preprocessing_version,
        requires_authentication=record.requires_authentication,
        data_classification=record.data_classification,
        raw_file_exists=raw_exists,
        sample_file_exists=sample_exists,
        manual_download_instructions=record.manual_download_instructions,
        last_record_count=record.last_record_count,
        last_processed_at=record.last_processed_at,
    )


def sync_and_list_datasets(db: Session, settings: Settings) -> DatasetListResponse:
    """Sync dataset JSON manifests into isolated research DB tables and return catalog."""
    datasets_root = resolve_datasets_root(settings)
    raw_manifests = _load_manifest_files(datasets_root)
    raw_map: dict[str, dict[str, Any]] = {}

    for meta in raw_manifests:
        dataset_id = meta["dataset_id"]
        raw_map[dataset_id] = meta
        existing = db.get(DatasetManifestRecord, dataset_id)
        if existing is None:
            existing = DatasetManifestRecord(
                dataset_id=dataset_id,
                dataset_name=meta["dataset_name"],
                original_source=meta["original_source"],
                download_date=_parse_iso_datetime(meta.get("download_date")),
                dataset_version=meta["dataset_version"],
                license_or_usage_terms=meta["license_or_usage_terms"],
                sha256_checksum=meta.get("sha256_checksum"),
                original_file_size=meta.get("original_file_size"),
                selected_subset=meta["selected_subset"],
                processing_status=meta.get("processing_status", "not_downloaded"),
                preprocessing_version=meta.get("preprocessing_version", "1.0.0"),
                requires_authentication=bool(meta.get("requires_authentication", False)),
                data_classification=meta.get("data_classification", "research_dataset"),
                manual_download_instructions=meta.get("manual_download_instructions", ""),
            )
            db.add(existing)
        else:
            existing.dataset_name = meta["dataset_name"]
            existing.original_source = meta["original_source"]
            existing.dataset_version = meta["dataset_version"]
            existing.license_or_usage_terms = meta["license_or_usage_terms"]
            existing.selected_subset = meta["selected_subset"]
            existing.preprocessing_version = meta.get("preprocessing_version", "1.0.0")
            existing.requires_authentication = bool(
                meta.get("requires_authentication", False)
            )
            existing.data_classification = meta.get(
                "data_classification", "research_dataset"
            )
            existing.manual_download_instructions = meta.get(
                "manual_download_instructions", ""
            )

        record_count = db.scalar(
            select(func.count(ResearchNormalizedRecord.id)).where(
                ResearchNormalizedRecord.dataset_id == dataset_id
            )
        )
        existing.last_record_count = int(record_count or 0)

    db.commit()

    rows = db.scalars(
        select(DatasetManifestRecord).order_by(DatasetManifestRecord.dataset_id.asc())
    ).all()
    items = [
        _to_manifest_response(row, raw_map.get(row.dataset_id, {}), datasets_root)
        for row in rows
    ]
    return DatasetListResponse(
        items=items,
        total=len(items),
        isolation_notice=ISOLATION_NOTICE,
    )


def process_research_dataset(
    db: Session,
    settings: Settings,
    *,
    dataset_id: str,
    source_mode: str = "sample",
    limit: int = 500,
) -> DatasetProcessResponse:
    """Process an isolated research or representative sample dataset file."""
    sync_and_list_datasets(db, settings)
    datasets_root = resolve_datasets_root(settings)
    raw_manifests = {m["dataset_id"]: m for m in _load_manifest_files(datasets_root)}

    manifest = db.get(DatasetManifestRecord, dataset_id)
    if manifest is None or dataset_id not in raw_manifests:
        raise NotFoundError(f"Research dataset '{dataset_id}' not found.")

    meta = raw_manifests[dataset_id]
    rel_key = "raw_relative_path" if source_mode == "raw" else "sample_relative_path"
    rel_path = meta.get(rel_key, "")
    target_file = _resolve_repo_relative_path(datasets_root, rel_path)

    if not target_file.is_file():
        raise AppError(
            f"Requested {source_mode} file for '{dataset_id}' is not present at '{rel_path}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            details={
                "dataset_id": dataset_id,
                "source_mode": source_mode,
                "manual_download_instructions": manifest.manual_download_instructions,
            },
        )

    sha256 = calculate_sha256_file(target_file)
    file_size = target_file.stat().st_size

    registry = get_dataset_processor_registry()
    processor = registry.get(dataset_id)

    started = time.perf_counter()
    parse_result = processor.process_file(target_file, settings, limit=limit)
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

    data_origin = (
        "synthetic_dataset"
        if source_mode == "sample"
        else manifest.data_classification or "research_dataset"
    )

    existing_refs = set(
        db.scalars(
            select(ResearchNormalizedRecord.source_record_ref).where(
                ResearchNormalizedRecord.dataset_id == dataset_id,
                ResearchNormalizedRecord.preprocessing_version
                == parse_result.preprocessing_version,
            )
        ).all()
    )

    saved_count = 0
    duplicates_skipped = 0
    for rec in parse_result.records:
        if rec.source_record_ref in existing_refs:
            duplicates_skipped += 1
            continue
        existing_refs.add(rec.source_record_ref)
        db.add(
            ResearchNormalizedRecord(
                dataset_id=dataset_id,
                data_origin=data_origin,
                source_record_ref=rec.source_record_ref,
                record_type=rec.record_type,
                observed_timestamp=rec.observed_timestamp,
                original_timestamp=rec.original_timestamp,
                timezone_info=rec.timezone_info,
                timestamp_quality=rec.timestamp_quality,
                fields_json=rec.fields,
                extracted_indicators_json=rec.extracted_indicators,
                preprocessing_version=parse_result.preprocessing_version,
            )
        )
        saved_count += 1

    now = datetime.now(timezone.utc)
    manifest.sha256_checksum = sha256
    manifest.original_file_size = file_size
    if source_mode == "raw" and manifest.download_date is None:
        manifest.download_date = now
    manifest.last_processed_at = now
    manifest.processing_status = (
        "processed_sample" if source_mode == "sample" else "processed_raw"
    )
    if parse_result.invalid_records > 0 and len(parse_result.records) == 0:
        manifest.processing_status = "failed"

    db.flush()
    total_records = db.scalar(
        select(func.count(ResearchNormalizedRecord.id)).where(
            ResearchNormalizedRecord.dataset_id == dataset_id
        )
    )
    manifest.last_record_count = int(total_records or 0)

    processed_dir = datasets_root / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    summary_payload = {
        "dataset_id": dataset_id,
        "source_mode": source_mode,
        "data_origin": data_origin,
        "sha256_checksum": sha256,
        "file_size": file_size,
        "records_parsed": len(parse_result.records),
        "records_saved": saved_count,
        "invalid_records": parse_result.invalid_records,
        "duplicates_skipped": duplicates_skipped,
        "processing_time_ms": elapsed_ms,
        "errors": parse_result.errors[:20],
        "processed_at": now.isoformat(),
    }
    (processed_dir / f"{dataset_id}_summary.json").write_text(
        json.dumps(summary_payload, indent=2),
        encoding="utf-8",
    )

    db.commit()
    db.refresh(manifest)

    return DatasetProcessResponse(
        dataset_id=dataset_id,
        source_mode=source_mode,
        data_origin=data_origin,
        records_parsed=len(parse_result.records),
        records_saved=saved_count,
        invalid_records=parse_result.invalid_records,
        duplicates_skipped=duplicates_skipped,
        sha256_checksum=sha256,
        file_size=file_size,
        processing_time_ms=elapsed_ms,
        errors=parse_result.errors[:20],
        manifest=_to_manifest_response(manifest, meta, datasets_root),
    )


def list_dataset_records(
    db: Session,
    *,
    dataset_id: str,
    limit: int = 200,
    offset: int = 0,
) -> DatasetRecordsListResponse:
    """List normalized records stored for an isolated research dataset."""
    manifest = db.get(DatasetManifestRecord, dataset_id)
    if manifest is None:
        raise NotFoundError(f"Research dataset '{dataset_id}' not found.")

    total = int(
        db.scalar(
            select(func.count(ResearchNormalizedRecord.id)).where(
                ResearchNormalizedRecord.dataset_id == dataset_id
            )
        )
        or 0
    )
    rows = db.scalars(
        select(ResearchNormalizedRecord)
        .where(ResearchNormalizedRecord.dataset_id == dataset_id)
        .order_by(ResearchNormalizedRecord.created_at.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    return DatasetRecordsListResponse(
        dataset_id=dataset_id,
        total=total,
        items=[
            ResearchRecordResponse(
                id=row.id,
                dataset_id=row.dataset_id,
                data_origin=row.data_origin,
                source_record_ref=row.source_record_ref,
                record_type=row.record_type,
                observed_timestamp=row.observed_timestamp,
                original_timestamp=row.original_timestamp,
                timezone_info=row.timezone_info,
                timestamp_quality=row.timestamp_quality,
                fields=row.fields_json,
                extracted_indicators=row.extracted_indicators_json,
                preprocessing_version=row.preprocessing_version,
            )
            for row in rows
        ],
    )
