"""InterviewSession 领域模型：开场快照与问答交替。"""

from __future__ import annotations

from src.domain.interview import (
    HistoryKind,
    InterviewHistoryItem,
    InterviewStatus,
    create_interview_session,
)


def test_create_session_freezes_profiles(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match, session_id="abc123def456")
    assert session.session_id == "abc123def456"
    assert session.status == InterviewStatus.PENDING
    assert session.history == []
    assert session.candidate.basic_info.name == "张三"
    assert session.job.title == "Java开发工程师"
    assert session.match.interview_tasks


def test_wrap_up_threshold_capped_by_max_duration(candidate, job, match) -> None:
    session = create_interview_session(
        candidate,
        job,
        match,
        max_duration_minutes=40,
        wrap_up_threshold_minutes=50,
    )
    assert session.wrap_up_threshold_minutes == 40


def test_awaiting_answer_follows_last_history_kind(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    assert session.awaiting_answer() is False
    session.history.append(InterviewHistoryItem(kind=HistoryKind.QUESTION, text="第一题？"))
    assert session.awaiting_answer() is True
    session.history.append(InterviewHistoryItem(kind=HistoryKind.ANSWER, text="我做过。"))
    assert session.awaiting_answer() is False
    assert session.question_count() == 1


def test_elapsed_minutes_since_uses_created_at(candidate, job, match) -> None:
    from datetime import datetime, timedelta, timezone

    session = create_interview_session(candidate, job, match)
    now = datetime.now(timezone.utc)
    session.created_at = now - timedelta(minutes=12, seconds=40)
    assert session.elapsed_minutes_since(now) == 12


def test_elapsed_minutes_since_caps_at_completed_at(candidate, job, match) -> None:
    from datetime import datetime, timedelta, timezone

    session = create_interview_session(candidate, job, match)
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    ended = start + timedelta(minutes=18)
    session.created_at = start
    session.completed_at = ended
    later = datetime.now(timezone.utc)
    assert session.elapsed_minutes_since(later) == 18


def test_session_round_trip_json(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match, session_id="roundtrip0001")
    dumped = session.model_dump(mode="json")
    restored = type(session).model_validate(dumped)
    assert restored.session_id == session.session_id
    assert restored.match.interview_tasks[0].name == "Kubernetes"
