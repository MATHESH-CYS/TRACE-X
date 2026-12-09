import hashlib
from pathlib import Path

CHUNK_SIZE = 65536


def calculate_sha256_bytes(data: bytes) -> str:
    """Compute lowercase hexadecimal SHA-256 digest for an in-memory buffer."""
    return hashlib.sha256(data).hexdigest()


def calculate_sha256_file(file_path: Path) -> str:
    """Compute SHA-256 digest of a file on disk using read-only streaming."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()
