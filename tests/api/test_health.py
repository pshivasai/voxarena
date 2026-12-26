from pathlib import Path

from fastapi.testclient import TestClient

from api.app import create_app


def test_health_reports_ok(tmp_path: Path) -> None:
    response = TestClient(create_app(data_dir=tmp_path)).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
