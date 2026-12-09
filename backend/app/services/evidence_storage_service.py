from pathlib import Path
from uuid import UUID

from app.core.config import Settings


def get_storage_root(settings: Settings) -> Path:
    """Resolve and ensure the controlled evidence storage root outside frontend/public."""
    configured = Path(settings.STORAGE_DIR)
    if not configured.is_absolute():
        backend_root = Path(__file__).resolve().parents[2]
        configured = backend_root / configured
    resolved = configured.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def store_evidence_bytes(
    *,
    settings: Settings,
    case_id: UUID,
    evidence_id: str,
    extension: str,
    content: bytes,
) -> tuple[str, str]:
    """
    Persist unmodified evidence bytes under a UUID-named path inside storage root.

    Returns `(stored_filename, relative_storage_path)`.
    """
    storage_root = get_storage_root(settings)
    case_dir = (storage_root / "evidence" / str(case_id)).resolve()
    if not case_dir.is_relative_to(storage_root):
        raise ValueError("Resolved case storage path escapes storage root.")

    case_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{evidence_id}.{extension}"
    target_path = (case_dir / stored_filename).resolve()
    if not target_path.is_relative_to(case_dir):
        raise ValueError("Resolved evidence file path escapes case storage directory.")

    with target_path.open("wb") as handle:
        handle.write(content)

    relative_path = target_path.relative_to(storage_root).as_posix()
    return stored_filename, relative_path


def resolve_evidence_path(settings: Settings, relative_storage_path: str) -> Path:
    """Safely resolve a stored relative evidence path inside the controlled storage root."""
    storage_root = get_storage_root(settings)
    candidate = (storage_root / relative_storage_path).resolve()
    if not candidate.is_relative_to(storage_root):
        raise ValueError("Attempted access outside controlled evidence storage root.")
    return candidate


def remove_evidence_file(settings: Settings, relative_storage_path: str) -> None:
    """Best-effort cleanup if database persistence fails after writing to disk."""
    try:
        path = resolve_evidence_path(settings, relative_storage_path)
        if path.exists() and path.is_file():
            path.unlink()
    except Exception:
        pass
