from fastapi.testclient import TestClient

from shared.transcript import Utterance
from tests.api.conftest import SESSION_BODY


def finished_session(client: TestClient) -> str:
    session_id = str(client.post("/api/sessions", json=SESSION_BODY).json()["session_id"])
    store = client.app.state.store  # type: ignore[attr-defined]
    record = store.get(session_id)
    record.transcript = [
        Utterance(speaker_id="user", text="AI creates jobs.", start_s=0, end_s=3),
        Utterance(speaker_id="agent-1", text="No it does not.", start_s=4, end_s=6),
    ]
    record.ended_reason = "time_up"
    store.save(record)
    return session_id


def test_report_is_generated_saved_and_listed(client: TestClient) -> None:
    session_id = finished_session(client)
    assert client.get(f"/api/sessions/{session_id}/report").status_code == 404

    created = client.post(f"/api/sessions/{session_id}/report")

    assert created.status_code == 200
    report = created.json()
    assert report["ai_available"] is True
    assert report["overall_score"] == 6.0
    assert len(report["metrics"]) == 7
    assert client.get(f"/api/sessions/{session_id}/report").json() == report
    assert client.get(f"/api/sessions/{session_id}").json()["has_report"] is True

    [summary] = client.get("/api/sessions").json()
    assert summary["session_id"] == session_id
    assert summary["overall_score"] == 6.0
    assert summary["ended_reason"] == "time_up"


def test_existing_report_is_reused_unless_regenerated(client: TestClient, services) -> None:  # type: ignore[no-untyped-def]
    session_id = finished_session(client)
    first = client.post(f"/api/sessions/{session_id}/report").json()
    calls = len(services.llm.calls)

    assert client.post(f"/api/sessions/{session_id}/report").json() == first
    assert len(services.llm.calls) == calls

    client.post(f"/api/sessions/{session_id}/report?regenerate=true")
    assert len(services.llm.calls) > calls


def test_report_for_unknown_session_is_404(client: TestClient) -> None:
    assert client.post("/api/sessions/abcdef123456/report").status_code == 404
    assert client.get("/api/sessions/abcdef123456/report").status_code == 404


def test_session_detail_includes_transcript(client: TestClient) -> None:
    session_id = finished_session(client)
    detail = client.get(f"/api/sessions/{session_id}").json()
    assert [u["text"] for u in detail["transcript"]] == ["AI creates jobs.", "No it does not."]
    assert detail["ended_reason"] == "time_up"
