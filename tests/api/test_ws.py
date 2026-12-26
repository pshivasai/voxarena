import json
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from api.services import Services
from tests.api.conftest import SESSION_BODY
from tests.fakes.voice import FakeSTT


def create(client: TestClient) -> str:
    return str(client.post("/api/sessions", json=SESSION_BODY).json()["session_id"])


def receive_until(ws, message_type: str, limit: int = 50) -> dict:  # type: ignore[no-untyped-def]
    for _ in range(limit):
        message = json.loads(ws.receive_text())
        if message["type"] == message_type:
            return message
    raise AssertionError(f"no {message_type} message")


def test_session_socket_runs_the_discussion_and_ends(client: TestClient) -> None:
    session_id = create(client)
    with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
        ws.send_text(json.dumps({"type": "start"}))
        assert receive_until(ws, "timer")["remaining_s"] == 300
        phrase = receive_until(ws, "phrase")
        assert phrase["speaker_id"] == "moderator"
        assert phrase["audio_b64"]

        ws.send_text(json.dumps({"type": "end"}))
        assert receive_until(ws, "session_ended")["reason"] == "user_ended"


def test_finished_session_is_saved_with_its_end_reason(client: TestClient) -> None:
    session_id = create(client)
    with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
        ws.send_text(json.dumps({"type": "start"}))
        receive_until(ws, "phrase")
        ws.send_text(json.dumps({"type": "end"}))
        receive_until(ws, "session_ended")
    time.sleep(0.2)
    store = client.app.state.store  # type: ignore[attr-defined]
    record = type(store)(store._root).get(session_id)  # fresh store reads the file
    assert record is not None and record.ended_reason == "user_ended"


def test_audio_frames_reach_speech_to_text_when_mic_is_on(
    client: TestClient, services: Services
) -> None:
    session_id = create(client)
    with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
        ws.send_text(json.dumps({"type": "start"}))
        receive_until(ws, "timer")
        ws.send_text(json.dumps({"type": "mic", "on": True}))
        ws.send_bytes(b"\x01\x00" * 1600)
        ws.send_text(json.dumps({"type": "end"}))
        receive_until(ws, "session_ended")
    assert isinstance(services.stt, FakeSTT)
    assert b"\x01\x00" * 1600 in services.stt.stream.audio


def test_malformed_message_gets_a_notice(client: TestClient) -> None:
    session_id = create(client)
    with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
        ws.send_text("{not json")
        assert receive_until(ws, "notice")["message"]
        ws.send_text(json.dumps({"type": "end"}))
        receive_until(ws, "session_ended")


def test_abrupt_disconnect_shuts_the_session_down_cleanly(client: TestClient) -> None:
    session_id = create(client)
    connection = client.websocket_connect(f"/ws/sessions/{session_id}")
    ws = connection.__enter__()
    ws.send_text(json.dumps({"type": "start"}))
    receive_until(ws, "phrase")
    ws.close(1000)
    time.sleep(0.3)  # the test client cancels the app on exit; let cleanup finish first
    connection.__exit__(None, None, None)
    assert client.get(f"/api/sessions/{session_id}").status_code == 200


def test_unknown_session_is_rejected(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as info,
        client.websocket_connect("/ws/sessions/nope") as ws,
    ):
        ws.receive_text()
    assert info.value.code == 4404
