import csv
import io
import json
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core.config import Settings

READ_CHUNK_SIZE = 65536


class EvidenceValidationError(Exception):
    """Raised when an uploaded evidence file fails validation checks."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated file metadata and unmodified raw bytes ready for storage."""

    original_filename: str
    extension: str
    mime_type: str | None
    content: bytes


def validate_filename(raw_filename: str | None, allowed_extensions: list[str]) -> tuple[str, str]:
    """Validate client filename against traversal, invalid chars, and allowed extensions."""
    if not raw_filename or not raw_filename.strip():
        raise EvidenceValidationError("INVALID_FILENAME", "Filename is missing.")

    filename = raw_filename.strip()

    if len(filename) > 255:
        raise EvidenceValidationError(
            "INVALID_FILENAME",
            "Filename exceeds the 255-character limit.",
        )

    if any(ord(ch) < 32 for ch in filename) or "\x00" in filename:
        raise EvidenceValidationError(
            "INVALID_FILENAME",
            "Filename contains invalid control characters.",
        )

    if "/" in filename or "\\" in filename or ".." in filename or ":" in filename:
        raise EvidenceValidationError(
            "INVALID_FILENAME",
            "Filename contains disallowed path or traversal characters.",
        )

    path_obj = Path(filename)
    ext = path_obj.suffix.lower().lstrip(".")
    stem = path_obj.stem.strip()

    if not stem or filename.startswith("."):
        raise EvidenceValidationError(
            "INVALID_FILENAME",
            "Filename must include a valid base name and extension.",
        )

    allowed = {item.lower().lstrip(".") for item in allowed_extensions}
    if not ext or ext not in allowed:
        allowed_display = ", ".join(sorted(item.upper() for item in allowed))
        raise EvidenceValidationError(
            "INVALID_EXTENSION",
            f"Unsupported file extension '.{ext or 'none'}'. Allowed formats: {allowed_display}.",
        )

    return filename, ext


def read_bounded_upload(upload_file: UploadFile, max_size_bytes: int) -> bytes:
    """Read uploaded stream safely without exceeding the configured byte ceiling."""
    upload_file.file.seek(0)
    buffer = bytearray()
    while True:
        chunk = upload_file.file.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_size_bytes:
            raise EvidenceValidationError(
                "FILE_TOO_LARGE",
                f"File exceeds the maximum allowed size of {max_size_bytes} bytes.",
            )

    if len(buffer) == 0:
        raise EvidenceValidationError(
            "EMPTY_FILE",
            "Uploaded file is empty (0 bytes).",
        )

    return bytes(buffer)


def validate_content(content: bytes, extension: str) -> None:
    """Perform safe, non-executing structural validation for allowed text evidence formats."""
    if b"\x00" in content:
        raise EvidenceValidationError(
            "INVALID_CONTENT",
            "Binary or null-byte payloads are not permitted for text evidence formats.",
        )

    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise EvidenceValidationError(
            "INVALID_CONTENT",
            "File content is not valid UTF-8 encoded text.",
        ) from exc

    if extension == "json":
        try:
            json.loads(decoded)
        except json.JSONDecodeError as exc:
            raise EvidenceValidationError(
                "INVALID_JSON",
                f"Malformed JSON content: {exc.msg}.",
            ) from exc
    elif extension == "csv":
        try:
            rows = [row for row in csv.reader(io.StringIO(decoded)) if any(cell.strip() for cell in row)]
        except csv.Error as exc:
            raise EvidenceValidationError(
                "INVALID_CSV",
                f"Malformed CSV content: {exc}.",
            ) from exc
        if not rows:
            raise EvidenceValidationError(
                "INVALID_CSV",
                "CSV file contains no readable rows.",
            )


def validate_upload_file(upload_file: UploadFile, settings: Settings) -> ValidatedUpload:
    """Run filename, extension, size, and content checks on an UploadFile."""
    filename, ext = validate_filename(
        upload_file.filename,
        settings.ALLOWED_EVIDENCE_EXTENSIONS,
    )
    content = read_bounded_upload(upload_file, settings.MAX_EVIDENCE_FILE_SIZE_BYTES)
    validate_content(content, ext)

    return ValidatedUpload(
        original_filename=filename,
        extension=ext,
        mime_type=upload_file.content_type,
        content=content,
    )
