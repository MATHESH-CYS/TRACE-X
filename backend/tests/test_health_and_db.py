from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient


def test_database_connectivity(db_session: Session) -> None:
    """Verify SQLAlchemy session executes queries against SQLite."""
    result = db_session.execute(text("SELECT 1")).scalar_one()
    assert result == 1


def test_health_endpoint(client: TestClient) -> None:
    """Verify GET /api/v1/health reports healthy application and connected DB."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "CyberTrace AI API"
    assert data["database"] == "connected"
    assert "timestamp" in data
