import hashlib
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings


def _create_test_case(client: TestClient, title: str = "Evidence Test Case") -> str:
    resp = client.post("/api/v1/cases", json={"title": title})
    assert resp.status_code == 201
    return resp.json()["id"]


def test_multiple_file_upload_and_storage(
    client: TestClient,
    test_settings: Settings,
) -> None:
    """Upload TXT, LOG, CSV, and JSON together and confirm storage, hashes, and inventory."""
    case_id = _create_test_case(client)

    txt_bytes = b"Investigator triage note: outbound beacon observed.\n"
    log_bytes = b"2026-12-09T05:00:00Z INFO auth login user=svc_backup src=10.10.1.44\n"
    csv_bytes = b"timestamp,src_ip,dst_ip,bytes\n2026-12-09T05:01:00Z,10.10.1.44,198.51.100.24,4096\n"
    json_bytes = b'{"event":"dns_query","domain":"telemetry-sync.example","qtype":"TXT"}'

    files = [
        ("files", ("notes.txt", txt_bytes, "text/plain")),
        ("files", ("auth.log", log_bytes, "text/plain")),
        ("files", ("netflow.csv", csv_bytes, "text/csv")),
        ("files", ("alerts.json", json_bytes, "application/json")),
    ]

    resp = client.post(f"/api/v1/cases/{case_id}/evidence", files=files)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_files"] == 4
    assert body["uploaded_count"] == 4
    assert body["failed_count"] == 0

    for item, raw in zip(body["results"], [txt_bytes, log_bytes, csv_bytes, json_bytes]):
        assert item["status"] == "uploaded"
        ev = item["evidence"]
        assert ev["sha256_hash"] == hashlib.sha256(raw).hexdigest()
        stored_path = Path(test_settings.STORAGE_DIR) / ev["storage_path"]
        assert stored_path.exists()
        assert stored_path.read_bytes() == raw

    inventory = client.get(f"/api/v1/cases/{case_id}/evidence")
    assert inventory.status_code == 200
    assert inventory.json()["total"] == 4

    csv_only = client.get(f"/api/v1/cases/{case_id}/evidence", params={"file_type": "csv"})
    assert csv_only.status_code == 200
    assert csv_only.json()["total"] == 1
    assert csv_only.json()["items"][0]["original_filename"] == "netflow.csv"


def test_partial_batch_preserves_valid_files_on_invalid_extension(
    client: TestClient,
) -> None:
    """A malformed or disallowed file must not discard valid files in the same batch."""
    case_id = _create_test_case(client)

    resp = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("valid.log", b"2026-12-09T05:00:00Z OK\n", "text/plain")),
            ("files", ("payload.exe", b"MZ-binary", "application/octet-stream")),
            ("files", ("broken.json", b"{not valid json", "application/json")),
        ],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["uploaded_count"] == 1
    assert body["failed_count"] == 2
    assert body["results"][0]["status"] == "uploaded"
    assert body["results"][1]["status"] == "failed"
    assert body["results"][1]["error_code"] == "INVALID_EXTENSION"
    assert body["results"][2]["status"] == "failed"
    assert body["results"][2]["error_code"] == "INVALID_JSON"

    inventory = client.get(f"/api/v1/cases/{case_id}/evidence").json()
    assert inventory["total"] == 1
    assert inventory["items"][0]["original_filename"] == "valid.log"


def test_oversized_file_rejected(
    client: TestClient,
    test_settings: Settings,
) -> None:
    """Files exceeding MAX_EVIDENCE_FILE_SIZE_BYTES are rejected cleanly."""
    case_id = _create_test_case(client)
    small_limit_settings = Settings(
        DATABASE_URL=test_settings.DATABASE_URL,
        STORAGE_DIR=test_settings.STORAGE_DIR,
        MAX_EVIDENCE_FILE_SIZE_BYTES=64,
    )
    client.app.dependency_overrides[get_settings] = lambda: small_limit_settings

    resp = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[("files", ("large.txt", b"A" * 128, "text/plain"))],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["uploaded_count"] == 0
    assert body["failed_count"] == 1
    assert body["results"][0]["error_code"] == "FILE_TOO_LARGE"


def test_empty_file_rejected(client: TestClient) -> None:
    """Zero-byte files are rejected with EMPTY_FILE error code."""
    case_id = _create_test_case(client)
    resp = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[("files", ("empty.txt", b"", "text/plain"))],
    )
    assert resp.status_code == 200
    result = resp.json()["results"][0]
    assert result["status"] == "failed"
    assert result["error_code"] == "EMPTY_FILE"


def test_missing_case_returns_404(client: TestClient) -> None:
    """Uploading or listing evidence for a non-existent case UUID returns 404."""
    missing_case_id = str(uuid.uuid4())

    post_resp = client.post(
        f"/api/v1/cases/{missing_case_id}/evidence",
        files=[("files", ("note.txt", b"hello", "text/plain"))],
    )
    assert post_resp.status_code == 404
    assert post_resp.json()["error"]["code"] == "NOT_FOUND"

    get_resp = client.get(f"/api/v1/cases/{missing_case_id}/evidence")
    assert get_resp.status_code == 404


def test_duplicate_hash_preserved_and_flagged(client: TestClient) -> None:
    """Duplicate content preserves separate records while flagging matching SHA-256."""
    case_id = _create_test_case(client)
    content = b"identical-log-entry-2026-12-09\n"

    first = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[("files", ("copy1.log", content, "text/plain"))],
    ).json()
    assert first["results"][0]["duplicate_detected"] is False

    second = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[("files", ("copy2.log", content, "text/plain"))],
    ).json()
    second_result = second["results"][0]
    assert second_result["status"] == "uploaded"
    assert second_result["duplicate_detected"] is True
    assert first["results"][0]["evidence"]["id"] in second_result["matching_evidence_ids"]

    inventory = client.get(f"/api/v1/cases/{case_id}/evidence").json()
    assert inventory["total"] == 2
    assert all(item["is_duplicate_hash"] is True for item in inventory["items"])


def test_invalid_filename_and_path_traversal_rejected(client: TestClient) -> None:
    """Traversal sequences and directory separators in filenames are rejected."""
    from app.services.upload_validation_service import (
        EvidenceValidationError,
        validate_filename,
    )
    import pytest

    case_id = _create_test_case(client)

    resp = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("../../evil.txt", b"traversal", "text/plain")),
            ("files", ("sub/dir.log", b"slash", "text/plain")),
            ("files", ("bad:name.csv", b"a,b\n1,2\n", "text/csv")),
            ("files", (".txt", b"dotfile", "text/plain")),
        ],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["uploaded_count"] == 0
    assert body["failed_count"] == 4
    assert all(item["error_code"] == "INVALID_FILENAME" for item in body["results"])

    for dangerous_name in [r"C:\temp\win.csv", r"..\..\evil.txt", "bad\x00.txt"]:
        with pytest.raises(EvidenceValidationError) as exc_info:
            validate_filename(dangerous_name, ["txt", "csv"])
        assert exc_info.value.code == "INVALID_FILENAME"


def test_evidence_retrieval_and_hash_integrity_verification(
    client: TestClient,
    test_settings: Settings,
) -> None:
    """Retrieve single evidence item and verify SHA-256 verification & tamper detection."""
    case_id = _create_test_case(client)
    raw = b"2026-12-09T06:00:00Z ALERT suspicious powershell invocation\n"

    upload = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[("files", ("endpoint.log", raw, "text/plain"))],
    ).json()
    evidence = upload["results"][0]["evidence"]
    evidence_id = evidence["id"]

    fetched = client.get(f"/api/v1/evidence/{evidence_id}")
    assert fetched.status_code == 200
    assert fetched.json()["original_filename"] == "endpoint.log"

    integrity = client.get(f"/api/v1/evidence/{evidence_id}/integrity")
    assert integrity.status_code == 200
    check = integrity.json()
    assert check["integrity_status"] == "verified"
    assert check["file_exists"] is True
    assert check["recorded_sha256"] == check["computed_sha256"]

    # Confirm tampering on disk is detected without altering recorded hash
    stored_path = Path(test_settings.STORAGE_DIR) / evidence["storage_path"]
    stored_path.write_bytes(b"tampered-content\n")

    tampered_check = client.get(f"/api/v1/evidence/{evidence_id}/integrity").json()
    assert tampered_check["integrity_status"] == "mismatch"
    assert tampered_check["recorded_sha256"] != tampered_check["computed_sha256"]

    missing_lookup = client.get(f"/api/v1/evidence/{uuid.uuid4()}")
    assert missing_lookup.status_code == 404
