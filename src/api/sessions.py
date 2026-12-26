"""REST routes for sessions and their reports. Thin: the logic lives in other modules."""

import asyncio
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from api.services import Services
from config.catalog import load_catalog
from config.session import SessionConfig, SessionRequest, build_session
from evaluation.report import Report
from evaluation.scorer import Scorer
from session.store import SessionRecord, SessionStore, SessionSummary
from shared.transcript import Utterance

router = APIRouter(prefix="/api/sessions")
_report_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
"""One report generation per session at a time (a second request waits, then reuses it)."""


class SessionCreated(BaseModel):
    session_id: str
    config: SessionConfig


class SessionDetail(BaseModel):
    session_id: str
    created_at: datetime
    config: SessionConfig
    transcript: list[Utterance]
    ended_reason: str | None
    has_report: bool


def store(request: Request) -> SessionStore:
    sessions: SessionStore = request.app.state.store
    return sessions


def _record(request: Request, session_id: str) -> SessionRecord:
    record = store(request).get(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return record


@router.post("", status_code=201)
async def create_session(body: SessionRequest, request: Request) -> SessionCreated:
    try:
        config = build_session(body, load_catalog())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return SessionCreated(session_id=store(request).create(config).session_id, config=config)


@router.get("")
async def list_sessions(request: Request) -> list[SessionSummary]:
    return store(request).list()


@router.get("/{session_id}")
async def get_session(session_id: str, request: Request) -> SessionDetail:
    record = _record(request, session_id)
    return SessionDetail(
        session_id=record.session_id,
        created_at=record.created_at,
        config=record.config,
        transcript=record.transcript,
        ended_reason=record.ended_reason,
        has_report=record.report is not None,
    )


@router.get("/{session_id}/report")
async def get_report(session_id: str, request: Request) -> Report:
    record = _record(request, session_id)
    if record.report is None:
        raise HTTPException(status_code=404, detail="No report yet")
    return record.report


@router.post("/{session_id}/report")
async def create_report(session_id: str, request: Request, regenerate: bool = False) -> Report:
    """Generate the report (once; pass regenerate=true to redo it). Can take ~10-30 s."""
    record = _record(request, session_id)
    async with _report_locks[session_id]:
        if record.report is not None and not regenerate:
            return record.report
        services: Services = request.app.state.services()
        record.report = await Scorer(services.llm).evaluate(record.config, record.transcript)
        store(request).save(record)
        return record.report
