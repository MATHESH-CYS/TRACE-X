import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.analysis import Entity
from app.models.evidence import EvidenceItem
from app.services.entity_extraction_service import extract_entities_from_text


def _create_case(client: TestClient, title: str = "Milestone 3 Case") -> str:
    resp = client.post("/api/v1/cases", json={"title": title})
    assert resp.status_code == 201
    return resp.json()["id"]


def test_all_entity_types_casing_and_invalid_values(
    client: TestClient,
) -> None:
    """Verify extraction, validation, normalization, and rejection of invalid/noisy tokens."""
    case_id = _create_case(client, "Entity Normalization & Filtering")

    txt_content = (
        "2026-12-09T05:00:00Z Contact Alice.Mercer@Example.COM or alice.mercer@example.com\n"
        "Callback +1 (415) 555-0192 and 415-555-0199 from 198.51.100.24 and 2001:0db8:0000:0000:0000:0000:0000:0001\n"
        "Download HTTPS://Payload.Example.COM:443/dropper?id=1 and TXN-2026-ab12 / txn-2026-AB12\n"
        "Noise to ignore: date 2026-12-09, version v1.2.3.4, bad ip 999.1.1.1, long number 98765432101234, bad@1.2\n"
    ).encode("utf-8")

    upload = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[("files", ("triage.txt", txt_content, "text/plain"))],
    )
    assert upload.status_code == 200
    evidence_id = upload.json()["results"][0]["evidence"]["id"]

    run_resp = client.post(f"/api/v1/cases/{case_id}/analysis-runs")
    assert run_resp.status_code == 201
    run = run_resp.json()
    assert run["status"] == "completed"
    assert run["processed_files"] == 1
    assert run["skipped_files"] == 0
    assert run["failed_files"] == 0
    assert run["records_created"] == 4

    entities_resp = client.get(f"/api/v1/cases/{case_id}/entities")
    assert entities_resp.status_code == 200
    entities = entities_resp.json()["items"]

    by_type_norm = {(e["entity_type"], e["normalized_value"]): e for e in entities}

    # Case-insensitive email merged into 1 entity with 2 occurrences
    email_ent = by_type_norm[("EMAIL", "alice.mercer@example.com")]
    assert email_ent["occurrence_count"] == 2
    assert {o["original_value"] for o in email_ent["occurrences"]} == {
        "Alice.Mercer@Example.COM",
        "alice.mercer@example.com",
    }

    # Transaction IDs merged into uppercase normalized value with 2 occurrences
    tx_ent = by_type_norm[("TRANSACTION_ID", "TXN-2026-AB12")]
    assert tx_ent["occurrence_count"] == 2

    # IPv4 + compressed IPv6
    assert ("IP", "198.51.100.24") in by_type_norm
    assert ("IP", "2001:db8::1") in by_type_norm

    # Normalized URL (default :443 stripped, lowercased host/scheme)
    assert ("URL", "https://payload.example.com/dropper?id=1") in by_type_norm

    # Phones extracted conservatively
    assert ("PHONE", "+14155550192") in by_type_norm
    assert ("PHONE", "4155550199") in by_type_norm

    # Invalid / noisy values must NOT appear
    all_norms = {e["normalized_value"] for e in entities}
    assert "999.1.1.1" not in all_norms
    assert "1.2.3.4" not in all_norms
    assert "2026-12-09" not in all_norms
    assert "98765432101234" not in all_norms
    assert "bad@1.2" not in all_norms

    # Records endpoint preserves line locators
    records_resp = client.get(f"/api/v1/evidence/{evidence_id}/records")
    assert records_resp.status_code == 200
    locators = [r["record_locator"] for r in records_resp.json()["items"]]
    assert locators == ["line:1", "line:2", "line:3", "line:4"]


def test_cross_file_occurrences_csv_json_variations_and_rerun_idempotency(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify cross-file tracking, CSV/JSON locators, missing timestamps, and idempotent re-runs."""
    case_a = _create_case(client, "Cross-File Case A")
    case_b = _create_case(client, "Isolated Case B")

    log_bytes = b"2026-12-09T06:10:00Z ALERT src=198.51.100.24 user=ops@cybertrace.local tx_id=PAY-998811\n"
    csv_bytes = (
        b"actor_email,source_ip,transaction_id\n"
        b"OPS@CYBERTRACE.LOCAL,198.51.100.24,PAY-998811\n"
    )
    json_bytes = (
        b'{"events":[{"ip":"198.51.100.24","url":"https://c2.example/beacon","ref":"PAY-998811"}],'
        b'"reviewer":"ops@cybertrace.local"}'
    )

    client.post(
        f"/api/v1/cases/{case_a}/evidence",
        files=[
            ("files", ("proxy.log", log_bytes, "text/plain")),
            ("files", ("ledger.csv", csv_bytes, "text/csv")),
            ("files", ("alerts.json", json_bytes, "application/json")),
        ],
    )
    # Upload same IP to Case B to prove case isolation
    client.post(
        f"/api/v1/cases/{case_b}/evidence",
        files=[("files", ("other.txt", b"Peer ip 198.51.100.24\n", "text/plain"))],
    )

    run1 = client.post(f"/api/v1/cases/{case_a}/analysis-runs").json()
    assert run1["processed_files"] == 3
    run2 = client.post(f"/api/v1/cases/{case_a}/analysis-runs").json()
    assert run2["id"] != run1["id"]
    assert run2["processed_files"] == 3

    client.post(f"/api/v1/cases/{case_b}/analysis-runs")

    # Separate analysis runs stored
    runs_list = client.get(f"/api/v1/cases/{case_a}/analysis-runs").json()
    assert runs_list["total"] == 2

    # Lookup single run
    run1_detail = client.get(f"/api/v1/analysis-runs/{run1['id']}").json()
    assert run1_detail["id"] == run1["id"]

    # Check Case A entities: re-running did NOT duplicate entities or inflate occurrence counts
    case_a_entities = client.get(
        f"/api/v1/cases/{case_a}/entities",
        params={"entity_type": "IP"},
    ).json()["items"]
    assert len(case_a_entities) == 1
    ip_ent = case_a_entities[0]
    assert ip_ent["occurrence_count"] == 3
    assert ip_ent["source_filenames"] == ["alerts.json", "ledger.csv", "proxy.log"]

    locators = {o["original_filename"]: o["record_locator"] for o in ip_ent["occurrences"]}
    assert locators["proxy.log"] == "line:1"
    assert locators["ledger.csv"] == "row:2:field:source_ip"
    assert locators["alerts.json"] == "$.events[0].ip"

    # CSV & JSON had no timestamps -> observed_timestamp is None
    csv_occ = next(o for o in ip_ent["occurrences"] if o["original_filename"] == "ledger.csv")
    assert csv_occ["observed_timestamp"] is None

    # Verify DB entity count for Case A + Case B has 2 separate IP entities (never mixed)
    ip_rows = db_session.query(Entity).filter(Entity.entity_type == "IP").all()
    assert len(ip_rows) == 2
    assert {row.case_id for row in ip_rows} == {case_a, case_b}


def test_parser_error_and_skipped_unsupported_file_handling(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Broken stored files fail gracefully while valid files complete and unsupported types skip."""
    case_id = _create_case(client, "Parser Error Handling")

    upload = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("good.txt", b"Valid host 10.20.30.40\n", "text/plain")),
            ("files", ("corrupt.json", b'{"valid": true}', "application/json")),
            ("files", ("legacy.eml", b"From: a@b.com", "text/plain")),
        ],
    ).json()

    # Manually corrupt corrupt.json on disk and register a skipped .eml row to test parser error/skip paths
    corrupt_ev = upload["results"][1]["evidence"]
    corrupt_path = Path(test_settings.STORAGE_DIR) / corrupt_ev["storage_path"]
    corrupt_path.write_text("{broken json!!!", encoding="utf-8")

    # Insert an unsupported evidence type directly to verify parser registry skip handling
    skipped_item = EvidenceItem(
        id=str(uuid.uuid4()),
        case_id=case_id,
        original_filename="archive.bin",
        stored_filename="archive.bin",
        storage_path="evidence/nonexistent/archive.bin",
        file_type="bin",
        mime_type="application/octet-stream",
        file_size=12,
        sha256_hash="0" * 64,
        processing_status="stored",
        is_duplicate_hash=False,
    )
    db_session.add(skipped_item)
    db_session.commit()

    run = client.post(f"/api/v1/cases/{case_id}/analysis-runs").json()
    assert run["status"] == "completed_with_errors"
    assert run["processed_files"] == 1
    assert run["failed_files"] == 1
    assert run["skipped_files"] == 1

    statuses = {r["original_filename"]: r for r in run["file_results"]}
    assert statuses["good.txt"]["status"] == "processed"
    assert statuses["corrupt.json"]["status"] == "failed"
    assert "Malformed JSON" in statuses["corrupt.json"]["error_message"]
    assert statuses["archive.bin"]["status"] == "skipped"


def test_labelled_extraction_precision_recall_f1(test_settings: Settings) -> None:
    """Measure real extraction precision, recall, and F1 on a labelled forensic dataset."""
    labelled_samples = [
        (
            "2026-12-09T04:12:00Z user=Admin@Corp-Sec.org ip=192.0.2.55 url=https://portal.corp-sec.org/login",
            {
                ("EMAIL", "admin@corp-sec.org"),
                ("IP", "192.0.2.55"),
                ("URL", "https://portal.corp-sec.org/login"),
            },
        ),
        (
            "Callback +44 20 7946 0958 or (415) 555-0144 for TXN-2026-778899; ignore 2026-12-09 and v2.1.0.4",
            {
                ("PHONE", "+442079460958"),
                ("PHONE", "4155550144"),
                ("TRANSACTION_ID", "TXN-2026-778899"),
            },
        ),
        (
            "Payment trace_id=PAY991122A failed from 2001:db8::42; ignore bad ip 300.400.1.1 and 12345678901",
            {
                ("TRANSACTION_ID", "PAY991122A"),
                ("IP", "2001:db8::42"),
            },
        ),
    ]

    true_positives = 0
    false_positives = 0
    false_negatives = 0

    for text, gold_set in labelled_samples:
        extracted = extract_entities_from_text(text, settings=test_settings)
        predicted_set = {(item.entity_type, item.normalized_value) for item in extracted}

        tp = len(predicted_set & gold_set)
        fp = len(predicted_set - gold_set)
        fn = len(gold_set - predicted_set)

        true_positives += tp
        false_positives += fp
        false_negatives += fn

    precision = true_positives / (true_positives + false_positives)
    recall = true_positives / (true_positives + false_negatives)
    f1 = (2 * precision * recall) / (precision + recall)

    assert precision == 1.0
    assert recall == 1.0
    assert f1 == 1.0
