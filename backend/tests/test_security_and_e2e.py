from io import BytesIO
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.core.config import Settings


def test_security_malicious_html_untrusted_urls_and_error_sanitization(
    client: TestClient,
) -> None:
    """Verify XSS/HTML payloads, untrusted URLs, and safe sanitized error responses."""
    xss_title = "XSS Audit <script>alert(1)</script> & <img src=x onerror=alert(1)>"
    case_resp = client.post(
        "/api/v1/cases",
        json={"title": xss_title, "lead_investigator": "SecLead <test@local>"},
    )
    assert case_resp.status_code == 201
    case_id = case_resp.json()["id"]

    # Evidence containing malicious HTML/JS and untrusted internal/external URLs
    evil_txt = (
        b"2026-12-09T10:00:00Z NOTE <script>alert('xss')</script> "
        b"url=http://169.254.169.254/latest/meta-data/ "
        b"and https://phish.example.test/login?next=<svg/onload=alert(1)>\n"
    )
    evil_json = b'{"payload":"<script>fetch(\'http://evil.invalid\')</script>","url":"http://169.254.169.254/latest/meta-data/"}'

    up = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("xss_notes.txt", evil_txt, "text/plain")),
            ("files", ("xss_events.json", evil_json, "application/json")),
            ("files", ("../escape.txt", b"bad", "text/plain")),
            ("files", ("script.exe", b"MZ", "application/octet-stream")),
        ],
    )
    assert up.status_code == 200
    assert up.json()["uploaded_count"] == 2
    assert up.json()["failed_count"] == 2

    run = client.post(f"/api/v1/cases/{case_id}/analysis-runs")
    assert run.status_code == 201

    # ReportLab PDF generation must safely escape <script>, &, and <img ...> without crashing
    pdf_resp = client.post(
        f"/api/v1/cases/{case_id}/report/generate",
        json={"analyst_notes": "Checked <script>alert(1)</script> & verified URLs are never fetched."},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")
    pdf_text = "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(pdf_resp.content)).pages)
    assert "XSS Audit" in pdf_text
    assert "169.254.169.254" in pdf_text

    # Error responses must never leak filesystem paths, tracebacks, or secrets
    missing_id = str(uuid.uuid4())
    for endpoint in (
        f"/api/v1/cases/{missing_id}",
        f"/api/v1/cases/{missing_id}/evidence",
        f"/api/v1/cases/{missing_id}/graph",
        f"/api/v1/cases/{missing_id}/report/preview",
    ):
        err = client.get(endpoint)
        assert err.status_code == 404
        raw = err.text
        assert "Traceback" not in raw
        assert "C:\\" not in raw
        assert "DATABASE_URL" not in raw


def test_cross_case_isolation_across_all_endpoints(client: TestClient) -> None:
    """Verify Case B cannot access or see any entities, correlations, findings, graph, or reports from Case A."""
    case_a = client.post("/api/v1/cases", json={"title": "Secret Case Alpha"}).json()["id"]
    case_b = client.post("/api/v1/cases", json={"title": "Empty Case Beta"}).json()["id"]

    client.post(
        f"/api/v1/cases/{case_a}/evidence",
        files=[
            ("files", ("a1.log", b"2026-12-09T11:00:00Z WARN Failed password for invalid user root from 203.0.113.55\n", "text/plain")),
            ("files", ("a2.txt", b"Contact alpha@secret.test from 203.0.113.55\n", "text/plain")),
        ],
    )
    client.post(f"/api/v1/cases/{case_a}/analysis-runs")

    # Case B remains completely isolated
    assert client.get(f"/api/v1/cases/{case_b}/evidence").json()["total"] == 0
    assert client.get(f"/api/v1/cases/{case_b}/entities").json()["total"] == 0
    assert client.get(f"/api/v1/cases/{case_b}/correlations").json()["total"] == 0
    assert client.get(f"/api/v1/cases/{case_b}/timeline").json()["comparable_count"] == 0
    assert client.get(f"/api/v1/cases/{case_b}/findings").json()["total"] == 0
    assert client.get(f"/api/v1/cases/{case_b}/graph").json()["nodes"] == []
    assert client.get(f"/api/v1/cases/{case_b}/report/preview").json()["evidence_inventory"] == []

    # Cross-case entity/finding lookup rejected with 404
    ent_a = client.get(f"/api/v1/cases/{case_a}/entities").json()["items"][0]["id"]
    finding_a = client.get(f"/api/v1/cases/{case_a}/findings").json()["items"][0]["finding_id"]
    assert client.get(f"/api/v1/cases/{case_b}/entities/{ent_a}/related").status_code == 404
    assert client.get(f"/api/v1/cases/{case_b}/findings/{finding_a}").status_code == 404


def test_complete_17_step_user_journey(
    client: TestClient,
    test_settings: Settings,
) -> None:
    """Execute the full 17-step CyberTrace AI investigation journey end-to-end."""
    # 1. Health check (application running & DB connected)
    health = client.get("/api/v1/health")
    assert health.status_code == 200 and health.json()["database"] == "connected"

    # 2. Create a new case
    case_resp = client.post(
        "/api/v1/cases",
        json={
            "title": "E2E Intrusion & Fraud Investigation",
            "priority": "high",
            "lead_investigator": "E. Vance",
        },
    )
    assert case_resp.status_code == 201
    case_id = case_resp.json()["id"]
    case_number = case_resp.json()["case_number"]

    # 3. Upload multiple evidence files
    auth_log = (
        "2026-12-09T12:00:00Z WARN Failed password for invalid user admin from 198.51.100.99 port 51001\n"
        "2026-12-09T12:00:20Z WARN Failed password for invalid user svc from 198.51.100.99 port 51002\n"
        "2026-12-09T12:00:40Z WARN Failed password for invalid user ops from 198.51.100.99 port 51003\n"
    ).encode("utf-8")
    tx_csv = (
        b"timestamp,account_email,transaction_id,src_ip,amount\n"
        b"2026-12-09T12:05:00Z,suspect@example.test,TXN-E2E-001,198.51.100.99,50.00\n"
        b"2026-12-09T12:05:30Z,suspect@example.test,TXN-E2E-002,198.51.100.99,55.00\n"
        b"2026-12-09T12:06:00Z,suspect@example.test,TXN-E2E-003,198.51.100.99,48.00\n"
        b"2026-12-09T12:06:30Z,suspect@example.test,TXN-E2E-004,198.51.100.99,7500.00\n"
    )
    notes_json = b'{"timestamp":"2026-12-09T12:07:00Z","contact":"suspect@example.test","tx_ref":"TXN-E2E-004","c2":"https://cdn.example.test/stage2"}'

    upload = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("auth.log", auth_log, "text/plain")),
            ("files", ("tx.csv", tx_csv, "text/csv")),
            ("files", ("notes.json", notes_json, "application/json")),
        ],
    )
    assert upload.status_code == 200
    assert upload.json()["uploaded_count"] == 3

    # 4-5. View evidence inventory & verify SHA-256 hashes
    inventory = client.get(f"/api/v1/cases/{case_id}/evidence").json()
    assert inventory["total"] == 3
    for ev in inventory["items"]:
        assert (Path(test_settings.STORAGE_DIR) / ev["storage_path"]).exists()
        integrity = client.get(f"/api/v1/evidence/{ev['id']}/integrity").json()
        assert integrity["integrity_status"] == "verified"

    # 6-8. Start analysis run, parse files, extract entities
    run = client.post(f"/api/v1/cases/{case_id}/analysis-runs").json()
    assert run["status"] == "completed"
    assert run["processed_files"] == 3
    assert run["entities_extracted"] >= 6

    # 9. View entity occurrences & source records
    entities = client.get(f"/api/v1/cases/{case_id}/entities").json()["items"]
    assert len(entities) >= 6
    sample_occ = entities[0]["occurrences"][0]
    recs = client.get(f"/api/v1/evidence/{sample_occ['evidence_id']}/records").json()
    assert recs["total"] >= 1

    # 10-11. View cross-source correlations
    corrs = client.get(f"/api/v1/cases/{case_id}/correlations").json()["items"]
    assert len(corrs) >= 3  # 198.51.100.99, suspect@example.test, TXN-E2E-004

    # 12. Reconstruct timeline
    timeline = client.get(f"/api/v1/cases/{case_id}/timeline").json()
    assert timeline["comparable_count"] >= 7

    # 13. Review suspicious findings
    findings = client.get(f"/api/v1/cases/{case_id}/findings").json()
    assert findings["total"] >= 4
    assert findings["risk_score_summary"]["total_score"] > 0
    finding_id = findings["items"][0]["finding_id"]
    finding_detail = client.get(f"/api/v1/cases/{case_id}/findings/{finding_id}").json()
    assert len(finding_detail["supporting_record_references"]) >= 1

    # 14-15. Open relationship graph & inspect supporting evidence
    graph = client.get(f"/api/v1/cases/{case_id}/graph").json()
    assert len(graph["nodes"]) >= 9
    assert len(graph["edges"]) >= 8

    # 16-17. Generate, download, and inspect PDF report
    pdf_resp = client.post(
        f"/api/v1/cases/{case_id}/report/generate",
        json={"analyst_notes": "All 17 E2E steps verified."},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    pdf_text = "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(pdf_resp.content)).pages)
    assert case_number in pdf_text
    assert "All 17 E2E steps verified." in pdf_text
    assert "TXN-E2E-004" in pdf_text
