from datetime import UTC, datetime
from pathlib import Path

from config.session import SessionConfig
from evaluation.report import Report
from session.store import SessionStore
from shared.transcript import Utterance


def report(score: float) -> Report:
    return Report(
        generated_at=datetime.now(UTC), ai_available=True, overall_score=score, summary="ok"
    )


def test_create_persists_and_reloads_from_disk(tmp_path: Path, session: SessionConfig) -> None:
    record = SessionStore(tmp_path).create(session)

    reloaded = SessionStore(tmp_path).get(record.session_id)  # fresh store: reads the file

    assert reloaded is not None
    assert reloaded.config == session
    assert reloaded.transcript == []
    assert (tmp_path / f"{record.session_id}.json").exists()


def test_save_updates_transcript_end_reason_and_report(
    tmp_path: Path, session: SessionConfig
) -> None:
    store = SessionStore(tmp_path)
    record = store.create(session)
    record.transcript = [Utterance(speaker_id="user", text="Hi", start_s=0, end_s=1)]
    record.ended_reason = "time_up"
    record.report = report(7.5)
    store.save(record)

    reloaded = SessionStore(tmp_path).get(record.session_id)

    assert reloaded is not None
    assert reloaded.transcript[0].text == "Hi"
    assert reloaded.ended_reason == "time_up"
    assert reloaded.report is not None and reloaded.report.overall_score == 7.5


def test_list_returns_newest_first_with_summary(tmp_path: Path, session: SessionConfig) -> None:
    store = SessionStore(tmp_path)
    first = store.create(session)
    second = store.create(session)
    second.report = report(6.0)
    store.save(second)

    summaries = store.list()

    assert [s.session_id for s in summaries] == [second.session_id, first.session_id]
    assert summaries[0].topic == session.topic.title
    assert summaries[0].overall_score == 6.0
    assert summaries[1].overall_score is None


def test_unknown_or_unsafe_ids_return_none(tmp_path: Path) -> None:
    store = SessionStore(tmp_path)
    assert store.get("abcdef123456") is None
    assert store.get("../../etc/passwd") is None


def test_corrupted_files_are_skipped_in_list(tmp_path: Path, session: SessionConfig) -> None:
    store = SessionStore(tmp_path)
    good = store.create(session)
    (tmp_path / "aaaaaaaaaaaa.json").write_text("{not json")

    assert [s.session_id for s in SessionStore(tmp_path).list()] == [good.session_id]
