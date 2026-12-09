from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfReader


def _create_case(client: TestClient, title: str, lead_investigator: str | None = "A. Mercer") -> str:
    payload = {"title": title}
    if lead_investigator is not None:
        payload["lead_investigator"] = lead_investigator
    resp = client.post("/api/v1/cases", json=payload)
    assert resp.status_code == 201
    return resp.json()["id"]


def test_relationship_graph_nodes_edges_filters_and_case_isolation(
    client: TestClient,
) -> None:
    """Verify NetworkX graph structure, valid supporting references, empty state, and case isolation."""
    empty_case_id = _create_case(client, "Empty Graph Case")
    empty_graph = client.get(f"/api/v1/cases/{empty_case_id}/graph")
    assert empty_graph.status_code == 200
    assert empty_graph.json()["nodes"] == []
    assert empty_graph.json()["edges"] == []

    case_a = _create_case(client, "Graph Case A")
    case_b = _create_case(client, "Graph Case B")

    log_a = b"2026-12-09T05:00:00Z ALERT src=198.51.100.77 user=victim@example.test\n"
    csv_a = (
        b"timestamp,account_email,transaction_id,src_ip,url,phone\n"
        b"2026-12-09T05:05:00Z,victim@example.test,TXN-G-100,198.51.100.77,https://drop.example.test/bin,+1-415-555-0192\n"
    )
    client.post(
        f"/api/v1/cases/{case_a}/evidence",
        files=[
            ("files", ("auth.log", log_a, "text/plain")),
            ("files", ("tx.csv", csv_a, "text/csv")),
        ],
    )
    client.post(
        f"/api/v1/cases/{case_b}/evidence",
        files=[("files", ("other.txt", b"Unrelated 10.99.99.99\n", "text/plain"))],
    )

    client.post(f"/api/v1/cases/{case_a}/analysis-runs")
    client.post(f"/api/v1/cases/{case_b}/analysis-runs")

    graph_a = client.get(f"/api/v1/cases/{case_a}/graph").json()
    node_types = {n["node_type"] for n in graph_a["nodes"]}
    assert {"EVIDENCE_FILE", "EMAIL", "PHONE", "IP", "URL", "TRANSACTION_ID"} <= node_types

    # Verify zero cross-case contamination
    labels_a = {n["display_label"] for n in graph_a["nodes"]}
    assert "10.99.99.99" not in labels_a
    assert "other.txt" not in labels_a

    # Verify every edge has valid supporting evidence references
    edge_types = {e["edge_type"] for e in graph_a["edges"]}
    assert "APPEARS_IN" in edge_types
    assert "SHARES_ENTITY" in edge_types
    assert "ASSOCIATED_THROUGH_RECORD" in edge_types
    for edge in graph_a["edges"]:
        assert len(edge["supporting_references"]) >= 1
        assert len(edge["supporting_evidence_ids"]) >= 1
        assert edge["explanation"]

    # Node type filtering & max_nodes display limit
    filtered = client.get(
        f"/api/v1/cases/{case_a}/graph",
        params={"node_types": "IP,EMAIL", "max_nodes": 10},
    ).json()
    assert {n["node_type"] for n in filtered["nodes"]} == {"IP", "EMAIL"}


def test_report_preview_pdf_generation_completeness_and_missing_data(
    client: TestClient,
) -> None:
    """Verify report preview, downloadable ReportLab PDF content, missing fields, and provenance."""
    # Case with missing lead_investigator and description to test Not Available handling
    case_id = _create_case(client, "Traceable Report Case", lead_investigator=None)

    auth_log = (
        "2026-12-09T09:00:00Z WARN Failed password for invalid user alice from 198.51.100.88 port 50001\n"
        "2026-12-09T09:00:20Z WARN Failed password for invalid user bob from 198.51.100.88 port 50002\n"
        "2026-12-09T09:00:40Z WARN Failed password for invalid user carol from 198.51.100.88 port 50003\n"
    ).encode("utf-8")
    tx_csv = (
        b"timestamp,account_email,transaction_id,src_ip,amount\n"
        b"2026-12-09T09:05:00Z,alice@example.test,TXN-REP-001,198.51.100.88,40.00\n"
        b"2026-12-09T09:06:00Z,alice@example.test,TXN-REP-002,198.51.100.88,45.00\n"
        b"2026-12-09T09:07:00Z,alice@example.test,TXN-REP-003,198.51.100.88,42.00\n"
        b"2026-12-09T09:08:00Z,alice@example.test,TXN-REP-004,198.51.100.88,9500.00\n"
    )

    up = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("auth.log", auth_log, "text/plain")),
            ("files", ("ledger.csv", tx_csv, "text/csv")),
        ],
    )
    assert up.status_code == 200
    hashes = [r["evidence"]["sha256_hash"] for r in up.json()["results"]]

    run_resp = client.post(f"/api/v1/cases/{case_id}/analysis-runs")
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    # Overview before generating PDF
    overview_before = client.get(f"/api/v1/cases/{case_id}/report")
    assert overview_before.status_code == 200
    assert overview_before.json()["has_generated_report"] is False

    # Preview endpoint
    preview_resp = client.get(f"/api/v1/cases/{case_id}/report/preview")
    assert preview_resp.status_code == 200
    preview = preview_resp.json()
    assert preview["investigator_display"] == "Not Available"
    assert preview["analysis_run_id"] == run_id
    assert len(preview["evidence_inventory"]) == 2
    assert len(preview["findings"]) >= 3
    for finding in preview["findings"]:
        assert len(finding["supporting_record_references"]) >= 1

    # Generate downloadable PDF with analyst notes
    gen_resp = client.post(
        f"/api/v1/cases/{case_id}/report/generate",
        json={"analyst_notes": "Confirmed test workstation exercise; escalate R001 and R004."},
    )
    assert gen_resp.status_code == 200
    assert gen_resp.headers["content-type"] == "application/pdf"
    assert "attachment; filename=\"CyberTrace_Report_" in gen_resp.headers["content-disposition"]
    assert gen_resp.content.startswith(b"%PDF-")

    # Parse generated PDF with pypdf and verify text/table completeness
    reader = PdfReader(BytesIO(gen_resp.content))
    assert len(reader.pages) >= 1
    full_text = "\n".join((page.extract_text() or "") for page in reader.pages)
    compact_text = "".join(full_text.split())

    assert "CyberTrace AI" in full_text
    assert case_id in full_text
    assert run_id in full_text
    assert "Not Available" in full_text
    assert "auth.log" in full_text
    assert "ledger.csv" in full_text
    assert hashes[0] in compact_text
    assert hashes[1] in compact_text
    assert "198.51.100.88" in full_text
    assert "TXN-REP-004" in full_text
    assert "R001" in full_text
    assert "R004" in full_text
    assert "Confirmed test workstation exercise" in full_text
    assert "Page 1" in full_text

    # Overview after generating PDF & download endpoint
    overview_after = client.get(f"/api/v1/cases/{case_id}/report").json()
    assert overview_after["has_generated_report"] is True
    assert overview_after["latest_report"]["filename"].endswith(".pdf")

    dl_resp = client.get(f"/api/v1/cases/{case_id}/report", params={"download": "true"})
    assert dl_resp.status_code == 200
    assert dl_resp.headers["content-type"] == "application/pdf"
    assert dl_resp.content == gen_resp.content
