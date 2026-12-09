from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.correlation import Relationship, RelationshipOccurrence


def _create_case(client: TestClient, title: str) -> str:
    resp = client.post("/api/v1/cases", json={"title": title})
    assert resp.status_code == 201
    return resp.json()["id"]


def test_cross_source_correlations_examples_filters_and_precision_recall(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify exact cross-source matching, explanations, filters, and precision/recall."""
    case_id = _create_case(client, "Milestone 4 Ground Truth Correlation Case")

    email_txt = b"2026-12-09T08:00:00Z From: Victim@Example.TEST\nSingle file only: solo@onlyone.test\n"
    server_log = (
        b"2026-12-09T08:05:00Z INFO user=victim@example.test src=198.51.100.24 "
        b"callback=+1-415-555-0199 url=https://portal.example.test/auth\n"
    )
    transaction_csv = (
        b"timestamp,account_email,transaction_id,src_ip,phone\n"
        b"2026-12-09T08:06:00Z,victim@example.test,TXN-TEST-001,198.51.100.24,+14155550199\n"
    )
    investigation_json = (
        b'{"case_ref":"TXN-TEST-001","c2_url":"HTTPS://PORTAL.EXAMPLE.TEST:443/auth",'
        b'"notes":"Unrelated lone phone +44 20 7946 0958"}'
    )

    up = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("email.txt", email_txt, "text/plain")),
            ("files", ("server.log", server_log, "text/plain")),
            ("files", ("transaction.csv", transaction_csv, "text/csv")),
            ("files", ("investigation.json", investigation_json, "application/json")),
        ],
    )
    assert up.status_code == 200
    assert up.json()["uploaded_count"] == 4

    run_resp = client.post(f"/api/v1/cases/{case_id}/analysis-runs")
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    corr_resp = client.get(f"/api/v1/cases/{case_id}/correlations")
    assert corr_resp.status_code == 200
    items = corr_resp.json()["items"]

    # Ground-truth expected cross-source normalized matches
    expected_correlations = {
        ("EMAIL", "victim@example.test"),
        ("TRANSACTION_ID", "TXN-TEST-001"),
        ("IP", "198.51.100.24"),
        ("PHONE", "+14155550199"),
        ("URL", "https://portal.example.test/auth"),
    }
    predicted_correlations = {(c["entity_type"], c["normalized_value"]) for c in items}

    tp = len(predicted_correlations & expected_correlations)
    fp = len(predicted_correlations - expected_correlations)
    fn = len(expected_correlations - predicted_correlations)
    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    assert precision == 1.0
    assert recall == 1.0

    by_key = {(c["entity_type"], c["normalized_value"]): c for c in items}

    email_corr = by_key[("EMAIL", "victim@example.test")]
    assert email_corr["source_file_count"] == 3
    assert email_corr["occurrence_count"] == 3
    assert email_corr["supporting_filenames"] == ["email.txt", "server.log", "transaction.csv"]
    assert "Victim@Example.TEST" in email_corr["original_values"]
    assert "victim@example.test" in email_corr["original_values"]
    assert "3 evidence files" in email_corr["explanation"]
    assert len(email_corr["supporting_occurrence_ids"]) == 3
    assert len(email_corr["source_record_references"]) == 3

    txn_corr = by_key[("TRANSACTION_ID", "TXN-TEST-001")]
    assert txn_corr["source_file_count"] == 2
    assert txn_corr["supporting_filenames"] == ["investigation.json", "transaction.csv"]
    assert len(txn_corr["source_record_references"]) == 2

    # Summary endpoint
    summary = client.get(f"/api/v1/cases/{case_id}/correlations/summary").json()
    assert summary["total_correlated_entities"] == 5
    assert summary["total_relationships"] == 5
    assert summary["distinct_source_files_involved"] == 4
    assert summary["total_entity_evidence_links"] >= 12
    assert summary["by_entity_type"]["EMAIL"] == 1
    assert summary["by_entity_type"]["TRANSACTION_ID"] == 1

    # Filter by entity_type and source_file
    filtered_tx = client.get(
        f"/api/v1/cases/{case_id}/correlations",
        params={"entity_type": "TRANSACTION_ID", "source_file": "investigation.json"},
    ).json()
    assert filtered_tx["total"] == 1
    assert filtered_tx["items"][0]["normalized_value"] == "TXN-TEST-001"

    # Verify normalized relationship_occurrences rows in SQLite
    rel_occ_count = (
        db_session.query(RelationshipOccurrence)
        .filter(RelationshipOccurrence.relationship_id == email_corr["relationship_id"])
        .count()
    )
    assert rel_occ_count == 3

    # Related entities endpoint for victim@example.test
    related = client.get(
        f"/api/v1/cases/{case_id}/entities/{email_corr['source_entity_id']}/related"
    )
    assert related.status_code == 200
    rel_data = related.json()
    assert rel_data["cross_source_correlation"]["relationship_id"] == email_corr["relationship_id"]
    assert len(rel_data["evidence_links"]) == 3
    co_occurring_norms = {r["normalized_value"] for r in rel_data["related_entities"]}
    assert "TXN-TEST-001" in co_occurring_norms
    assert "198.51.100.24" in co_occurring_norms

    # Verify run_id attached
    assert email_corr["analysis_run_id"] == run_id


def test_cross_case_isolation_type_separation_and_rerun_deduplication(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify cross-case isolation, type separation, and no duplicate correlations on re-run."""
    case_a = _create_case(client, "Isolation Case A")
    case_b = _create_case(client, "Isolation Case B")

    client.post(
        f"/api/v1/cases/{case_a}/evidence",
        files=[
            ("files", ("a1.txt", b"Email shared@example.test and url https://198.51.100.24/a\n", "text/plain")),
            ("files", ("a2.log", b"Email shared@example.test\n", "text/plain")),
        ],
    )
    client.post(
        f"/api/v1/cases/{case_b}/evidence",
        files=[
            ("files", ("b1.txt", b"Email shared@example.test\n", "text/plain")),
        ],
    )

    run1 = client.post(f"/api/v1/cases/{case_a}/analysis-runs").json()
    run2 = client.post(f"/api/v1/cases/{case_a}/analysis-runs").json()
    client.post(f"/api/v1/cases/{case_b}/analysis-runs")

    assert run1["id"] != run2["id"]

    # Case A has 1 cross-source match (shared@example.test); URL and IP are distinct types and only in a1.txt
    corr_a = client.get(f"/api/v1/cases/{case_a}/correlations").json()
    assert corr_a["total"] == 1
    assert corr_a["items"][0]["normalized_value"] == "shared@example.test"
    assert corr_a["items"][0]["analysis_run_id"] == run2["id"]

    # Case B has only 1 file -> 0 cross-source matches (never joined with Case A!)
    corr_b = client.get(f"/api/v1/cases/{case_b}/correlations").json()
    assert corr_b["total"] == 0

    # Cross-case entity lookup returns 404
    case_a_entity_id = corr_a["items"][0]["source_entity_id"]
    cross_lookup = client.get(f"/api/v1/cases/{case_b}/entities/{case_a_entity_id}/related")
    assert cross_lookup.status_code == 404

    # Previous run relationships are preserved in DB without duplicating within a run
    run1_rels = (
        db_session.query(Relationship)
        .filter(
            Relationship.analysis_run_id == run1["id"],
            Relationship.relationship_type == "CROSS_SOURCE_EXACT_MATCH",
        )
        .count()
    )
    run2_rels = (
        db_session.query(Relationship)
        .filter(
            Relationship.analysis_run_id == run2["id"],
            Relationship.relationship_type == "CROSS_SOURCE_EXACT_MATCH",
        )
        .count()
    )
    assert run1_rels == 1
    assert run2_rels == 1
