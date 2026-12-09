import uuid

from fastapi.testclient import TestClient


def test_create_case_success(client: TestClient) -> None:
    """Verify POST /api/v1/cases creates a case with UUID and UTC timestamps."""
    payload = {
        "title": "Suspicious Workstation Exfiltration",
        "case_number": "CT-2026-001",
        "description": "Outbound DNS tunneling triage.",
        "status": "open",
        "priority": "high",
        "lead_investigator": "A. Mercer",
    }
    response = client.post("/api/v1/cases", json=payload)
    assert response.status_code == 201

    data = response.json()
    parsed_uuid = uuid.UUID(data["id"])
    assert str(parsed_uuid) == data["id"]
    assert data["case_number"] == "CT-2026-001"
    assert data["title"] == payload["title"]
    assert data["status"] == "open"
    assert data["priority"] == "high"
    assert data["lead_investigator"] == "A. Mercer"
    assert data["created_at"]
    assert data["updated_at"]


def test_create_case_autogenerates_case_number(client: TestClient) -> None:
    """Verify omitting case_number generates a unique CT-prefixed identifier."""
    response = client.post(
        "/api/v1/cases",
        json={"title": "Phishing Mailbox Compromise"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["case_number"].startswith("CT-")
    assert data["status"] == "open"
    assert data["priority"] == "medium"


def test_create_case_duplicate_number_returns_409(client: TestClient) -> None:
    """Verify duplicate case_number is rejected with HTTP 409."""
    payload = {"title": "Initial Case", "case_number": "CT-2026-DUP"}
    first = client.post("/api/v1/cases", json=payload)
    assert first.status_code == 201

    second = client.post(
        "/api/v1/cases",
        json={"title": "Conflicting Case", "case_number": "ct-2026-dup"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "CONFLICT"


def test_list_cases_returns_created_items(client: TestClient) -> None:
    """Verify GET /api/v1/cases returns created cases and supports filters."""
    empty_resp = client.get("/api/v1/cases")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"items": [], "total": 0}

    client.post(
        "/api/v1/cases",
        json={"title": "Ransomware Triage", "status": "active", "priority": "critical"},
    )
    client.post(
        "/api/v1/cases",
        json={"title": "Insider USB Audit", "status": "open", "priority": "low"},
    )

    all_resp = client.get("/api/v1/cases")
    assert all_resp.status_code == 200
    assert all_resp.json()["total"] == 2

    filtered = client.get("/api/v1/cases", params={"status": "active"})
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "Ransomware Triage"


def test_get_case_by_id_success(client: TestClient) -> None:
    """Verify GET /api/v1/cases/{case_id} retrieves the matching case."""
    created = client.post(
        "/api/v1/cases",
        json={"title": "Cloud Token Abuse"},
    ).json()

    lookup = client.get(f"/api/v1/cases/{created['id']}")
    assert lookup.status_code == 200
    assert lookup.json()["id"] == created["id"]
    assert lookup.json()["title"] == "Cloud Token Abuse"


def test_get_case_invalid_or_missing_id(client: TestClient) -> None:
    """Verify missing UUID returns 404 and malformed UUID returns 422."""
    missing_id = str(uuid.uuid4())
    missing_resp = client.get(f"/api/v1/cases/{missing_id}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "NOT_FOUND"

    malformed_resp = client.get("/api/v1/cases/not-a-valid-uuid")
    assert malformed_resp.status_code == 422
    assert malformed_resp.json()["error"]["code"] == "VALIDATION_ERROR"
