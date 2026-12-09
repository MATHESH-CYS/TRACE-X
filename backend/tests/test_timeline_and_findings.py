import uuid

from fastapi.testclient import TestClient


def _create_case(client: TestClient, title: str) -> str:
    resp = client.post("/api/v1/cases", json={"title": title})
    assert resp.status_code == 201
    return resp.json()["id"]


def test_timeline_mixed_timezones_ambiguous_missing_invalid_and_equal_timestamps(
    client: TestClient,
) -> None:
    """Verify explicit timezone handling, ambiguity flagging, and stable equal-timestamp order."""
    case_id = _create_case(client, "Timeline Timestamp Semantics")

    # Note: 10:29:00+05:30 == 04:59:00Z (earlier than 05:00:00Z!)
    # Equal timestamps at 05:00:00Z should preserve file line order: First, Second.
    log_data = (
        "2026-12-09T05:00:00Z INFO First equal-timestamp event from 10.0.0.1\n"
        "2026-12-09T10:29:00+05:30 INFO Earlier IST event from 10.0.0.2\n"
        "2026-12-09T05:00:00Z INFO Second equal-timestamp event from 10.0.0.3\n"
        "2026-12-09 06:00:00 WARN Naive timestamp without timezone\n"
        "No timestamp on this triage line\n"
    ).encode("utf-8")

    email_data = (
        "Date: Tue, 09 Dec 2026 05:05:00 +0000\n"
        "From: analyst@example.test\n"
    ).encode("utf-8")

    csv_data = (
        b"timestamp,src_ip,amount\n"
        b"not-a-real-date,10.0.0.9,25.00\n"
    )

    up = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("mixed.log", log_data, "text/plain")),
            ("files", ("notice.txt", email_data, "text/plain")),
            ("files", ("bad_ts.csv", csv_data, "text/csv")),
        ],
    )
    assert up.status_code == 200
    assert up.json()["uploaded_count"] == 3

    run = client.post(f"/api/v1/cases/{case_id}/analysis-runs")
    assert run.status_code == 201

    tl = client.get(f"/api/v1/cases/{case_id}/timeline").json()
    assert tl["comparable_count"] == 4
    assert tl["ambiguous_count"] == 1
    assert tl["missing_count"] == 2  # line 5 of mixed.log + From: line of notice.txt
    assert tl["invalid_count"] == 1

    # Verify chronological ordering of comparable events only
    ordered_desc = [item["description"] for item in tl["items"]]
    assert "Earlier IST event" in ordered_desc[0]
    assert tl["items"][0]["timezone_info"] == "+05:30"
    assert "First equal-timestamp event" in ordered_desc[1]
    assert "Second equal-timestamp event" in ordered_desc[2]
    assert "Date: Tue, 09 Dec 2026 05:05:00 +0000" in ordered_desc[3]

    # Verify uncomparable items are flagged accurately and NOT silently assumed UTC
    uncomp_qualities = {u["timestamp_quality"]: u for u in tl["uncomparable_items"]}
    assert "AMBIGUOUS_NO_TIMEZONE" in uncomp_qualities
    assert uncomp_qualities["AMBIGUOUS_NO_TIMEZONE"]["normalized_timestamp"] is None
    assert "INVALID" in uncomp_qualities
    assert uncomp_qualities["INVALID"]["original_timestamp"] == "not-a-real-date"
    assert "MISSING" in uncomp_qualities

    # Events endpoint filters by timestamp_quality and date range
    all_events = client.get(
        f"/api/v1/cases/{case_id}/events",
        params={"timestamp_quality": "INVALID"},
    ).json()
    assert all_events["total"] == 1
    assert all_events["items"][0]["original_filename"] == "bad_ts.csv"

    date_filtered = client.get(
        f"/api/v1/cases/{case_id}/timeline",
        params={"start_date": "2026-12-09T05:00:00Z", "end_date": "2026-12-09T05:00:00Z"},
    ).json()
    assert date_filtered["total"] == 2


def test_detection_rules_r001_through_r005_risk_scoring_and_provenance(
    client: TestClient,
) -> None:
    """Verify R001-R005 triggers, provenance references, and non-double-counted 0-100 scoring."""
    case_id = _create_case(client, "Detection Rules R001-R005")

    auth_log = (
        "2026-12-09T08:00:00Z WARN Failed password for invalid user alice from 198.51.100.50 port 50001\n"
        "2026-12-09T08:00:45Z WARN Failed password for invalid user bob from 198.51.100.50 port 50002\n"
        "2026-12-09T08:01:20Z WARN Failed password for invalid user carol from 198.51.100.50 port 50003\n"
        "2026-12-09T08:02:00Z INFO user=alice@example.test src=198.51.100.50 accepted\n"
    ).encode("utf-8")

    tx_csv = (
        b"timestamp,account_email,transaction_id,src_ip,amount\n"
        b"2026-12-09T08:05:00Z,alice@example.test,TXN-1001,198.51.100.50,50.00\n"
        b"2026-12-09T08:05:30Z,alice@example.test,TXN-1002,198.51.100.50,55.00\n"
        b"2026-12-09T08:06:00Z,alice@example.test,TXN-1003,198.51.100.50,52.00\n"
        b"2026-12-09T08:06:30Z,alice@example.test,TXN-1004,198.51.100.50,5000.00\n"
    )

    client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("auth.log", auth_log, "text/plain")),
            ("files", ("tx.csv", tx_csv, "text/csv")),
        ],
    )

    run = client.post(f"/api/v1/cases/{case_id}/analysis-runs")
    assert run.status_code == 201

    findings_resp = client.get(f"/api/v1/cases/{case_id}/findings")
    assert findings_resp.status_code == 200
    body = findings_resp.json()

    triggered_rules = {item["rule_id"] for item in body["items"]}
    # Ground-truth expected rules for this synthetic scenario: R001, R002, R003, R004, R005
    expected_rules = {"R001", "R002", "R003", "R004", "R005"}
    assert triggered_rules == expected_rules

    # Check R004 specifically flagged 5000.00 and NOT 50/55/52
    r004_items = [f for f in body["items"] if f["rule_id"] == "R004"]
    assert len(r004_items) == 1
    assert "5000.00" in r004_items[0]["title"]
    assert r004_items[0]["severity"] == "HIGH"

    # Check R005 classified as LOW correlation finding
    r005_items = [f for f in body["items"] if f["rule_id"] == "R005"]
    assert len(r005_items) >= 2  # alice@example.test and 198.51.100.50 appear in both files
    assert all(f["severity"] == "LOW" for f in r005_items)

    # Check risk score summary does NOT double-count R005 and caps at 100
    risk = body["risk_score_summary"]
    assert 0 < risk["total_score"] <= 100
    r005_contrib = next(c for c in risk["contributions"] if c["rule_id"] == "R005")
    assert r005_contrib["points"] == 10
    assert r005_contrib["finding_count"] >= 2

    # Check single finding detail endpoint and provenance
    sample_finding = r004_items[0]
    detail = client.get(f"/api/v1/cases/{case_id}/findings/{sample_finding['finding_id']}")
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["rule"]["rule_id"] == "R004"
    assert len(detail_json["supporting_record_references"]) == 1
    assert detail_json["supporting_record_references"][0]["original_filename"] == "tx.csv"
    assert detail_json["supporting_record_references"][0]["record_locator"] == "row:5"

    # Missing/wrong finding lookup returns 404
    missing = client.get(f"/api/v1/cases/{case_id}/findings/{uuid.uuid4()}")
    assert missing.status_code == 404


def test_benign_baseline_produces_zero_false_positives(client: TestClient) -> None:
    """Normal baseline activity below thresholds must not trigger suspicious rules R001-R004."""
    case_id = _create_case(client, "Benign Baseline Activity")

    # Only 2 failed logins (below threshold 3), single account on IP, normal transaction amounts & spacing
    normal_log = (
        "2026-12-09T08:00:00Z WARN Failed password for alice from 10.10.0.5 port 50001\n"
        "2026-12-09T08:15:00Z WARN Failed password for alice from 10.10.0.5 port 50002\n"
        "2026-12-09T08:16:00Z INFO Accepted publickey for alice from 10.10.0.5 port 50003\n"
    ).encode("utf-8")

    normal_tx = (
        b"timestamp,account_email,transaction_id,amount\n"
        b"2026-12-09T09:00:00Z,alice@corp.test,TXN-2001,45.00\n"
        b"2026-12-09T09:30:00Z,alice@corp.test,TXN-2002,52.00\n"
        b"2026-12-09T10:00:00Z,alice@corp.test,TXN-2003,48.00\n"
    )

    client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files=[
            ("files", ("normal.log", normal_log, "text/plain")),
            ("files", ("normal_tx.csv", normal_tx, "text/csv")),
        ],
    )
    client.post(f"/api/v1/cases/{case_id}/analysis-runs")

    findings = client.get(f"/api/v1/cases/{case_id}/findings").json()["items"]
    assert findings == []
