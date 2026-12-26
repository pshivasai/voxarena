"""WebSocket route for a live session. Thin: it only moves messages to and from the runtime."""

import asyncio
import contextlib
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from api.services import Services
from config.catalog import load_catalog
from orchestrator.runtime import SessionRuntime
from session.store import SessionStore
from shared.protocol import NoticeMsg, ServerMessage, parse_client_message

log = logging.getLogger(__name__)
router = APIRouter()
UNKNOWN_SESSION = 4404


@router.websocket("/ws/sessions/{session_id}")
async def session_socket(websocket: WebSocket, session_id: str) -> None:
    store: SessionStore = websocket.app.state.store
    record = store.get(session_id)
    if record is None:
        await websocket.close(code=UNKNOWN_SESSION)
        return
    await websocket.accept()
    services: Services = websocket.app.state.services()

    async def send(message: ServerMessage) -> None:
        await websocket.send_text(message.model_dump_json())

    runtime = SessionRuntime(
        record.config,
        load_catalog(),
        llm=services.llm,
        stt=services.stt,
        tts=services.tts,
        send=send,
    )
    run_task = asyncio.create_task(runtime.run())
    try:
        await _pump(websocket, runtime, run_task)
    finally:
        run_task.cancel()
        await asyncio.gather(run_task, return_exceptions=True)
        record.transcript = list(runtime.transcript.utterances)
        record.ended_reason = runtime.end_reason or "disconnected"
        store.save(record)
        await _close_quietly(websocket)


async def _pump(
    websocket: WebSocket, runtime: SessionRuntime, run_task: asyncio.Task[None]
) -> None:
    while not run_task.done():
        receive = asyncio.create_task(websocket.receive())
        done, _ = await asyncio.wait({receive, run_task}, return_when=asyncio.FIRST_COMPLETED)
        if receive not in done:
            receive.cancel()
            return
        message = receive.result()
        if message["type"] == "websocket.disconnect":
            return
        if message.get("bytes"):
            await runtime.on_audio(message["bytes"])
        elif message.get("text"):
            try:
                await runtime.on_client(parse_client_message(message["text"]))
            except ValidationError:
                await websocket.send_text(
                    NoticeMsg(message="Ignored a malformed message.").model_dump_json()
                )


async def _close_quietly(websocket: WebSocket) -> None:
    with contextlib.suppress(RuntimeError, WebSocketDisconnect):
        await websocket.close()
