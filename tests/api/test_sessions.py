from fastapi.testclient import TestClient

from tests.api.conftest import SESSION_BODY


def test_create_session_returns_id_and_resolved_config(client: TestClient) -> None:
    response = client.post("/api/sessions", json=SESSION_BODY)

    assert response.status_code == 201
    body = response.json()
    assert body["session_id"]
    config = body["config"]
    assert config["user_name"] == "Priya"
    assert config["agents"][0]["stance"] == "against"
    assert config["agents"][0]["name"]
    detail = client.get(f"/api/sessions/{body['session_id']}").json()
    assert detail["config"] == config
    assert detail["transcript"] == []
    assert detail["ended_reason"] is None
    assert detail["has_report"] is False


def test_invalid_setup_returns_422_with_reason(client: TestClient) -> None:
    body = {**SESSION_BODY, "agents": [{"stance": "support_user"}]}
    response = client.post("/api/sessions", json=body)
    assert response.status_code == 422
    assert "oppose" in response.json()["detail"]


def test_malformed_body_returns_422(client: TestClient) -> None:
    assert client.post("/api/sessions", json={"topic": "x"}).status_code == 422


def test_unknown_session_returns_404(client: TestClient) -> None:
    assert client.get("/api/sessions/nope").status_code == 404
