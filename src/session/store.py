"""Sessions saved as one JSON file each, with an in-memory cache."""

import logging
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from config.session import SessionConfig
from evaluation.report import Report
from shared.transcript import Utterance

log = logging.getLogger(__name__)
_ID = re.compile(r"^[0-9a-f]{12}$")


class SessionRecord(BaseModel):
    session_id: str
    created_at: datetime
    config: SessionConfig
    transcript: list[Utterance] = Field(default_factory=list)
    ended_reason: str | None = None
    report: Report | None = None


class SessionSummary(BaseModel):
    session_id: str
    created_at: datetime
    topic: str
    user_name: str
    duration_minutes: int
    ended_reason: str | None
    overall_score: float | None


class SessionStore:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, SessionRecord] = {}

    def create(self, config: SessionConfig) -> SessionRecord:
        record = SessionRecord(
            session_id=uuid.uuid4().hex[:12], created_at=datetime.now(UTC), config=config
        )
        self.save(record)
        return record

    def get(self, session_id: str) -> SessionRecord | None:
        if not _ID.match(session_id):
            return None
        if session_id not in self._cache:
            record = self._read(self._path(session_id))
            if record is None:
                return None
            self._cache[session_id] = record
        return self._cache[session_id]

    def save(self, record: SessionRecord) -> None:
        self._cache[record.session_id] = record
        path = self._path(record.session_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(record.model_dump_json(indent=2))
        tmp.replace(path)

    def list(self) -> list[SessionSummary]:
        records = [r for p in self._root.glob("*.json") if (r := self._read(p)) is not None]
        records.sort(key=lambda r: r.created_at, reverse=True)
        return [_summary(r) for r in records]

    def _path(self, session_id: str) -> Path:
        return self._root / f"{session_id}.json"

    def _read(self, path: Path) -> SessionRecord | None:
        if not path.exists():
            return None
        try:
            return SessionRecord.model_validate_json(path.read_text())
        except (ValidationError, OSError) as exc:
            log.warning("Skipping unreadable session file %s: %s", path.name, exc)
            return None


def _summary(record: SessionRecord) -> SessionSummary:
    return SessionSummary(
        session_id=record.session_id,
        created_at=record.created_at,
        topic=record.config.topic.title,
        user_name=record.config.user_name,
        duration_minutes=record.config.duration_minutes,
        ended_reason=record.ended_reason,
        overall_score=record.report.overall_score if record.report else None,
    )
