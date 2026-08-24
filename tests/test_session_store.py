"""面试会话 JSON 落盘：start 后能离开进程再 continue。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.interview import HistoryKind
from src.interview.agent import InterviewAgent
from src.interview.context import MAX_ANSWER_TOKENS
from src.interview.exceptions import (
    InterviewAnswerTooLongError,
    InterviewError,
    InterviewSessionNotFoundError,
)
from src.interview.store import SessionStore, load_session, save_session
from tests.fakes import ScriptedGateway


def test_save_and_load_roundtrip(tmp_path: Path, candidate, job, match) -> None:
    store = SessionStore(tmp_path)
    gw = ScriptedGateway()
    session = InterviewAgent(gw).start(candidate, job, match)
    path = store.save(session)
    assert path.is_file()
    assert path.parent == tmp_path

    restored = store.load(session.session_id)
    assert restored.session_id == session.session_id
    assert restored.current_question == session.current_question
    assert restored.current_focus_name == "Kubernetes"
    assert restored.history[0].kind is HistoryKind.QUESTION
    assert restored.history[0].expected_points == session.history[0].expected_points


def test_load_missing_raises(tmp_path: Path) -> None:
    store = SessionStore(tmp_path)
    with pytest.raises(InterviewSessionNotFoundError, match="找不到"):
        store.load("deadbeefcafe")


def test_reject_path_traversal(tmp_path: Path) -> None:
    store = SessionStore(tmp_path)
    with pytest.raises(InterviewError, match="非法 session_id"):
        store.path_for("../secret")


def test_continue_after_reload(tmp_path: Path, candidate, job, match) -> None:
    store = SessionStore(tmp_path)
    gw = ScriptedGateway()
    agent = InterviewAgent(gw)
    session = agent.start(candidate, job, match)
    store.save(session)

    loaded = store.load(session.session_id)
    updated = agent.continue_(loaded, "我用 K8s 做过滚动发布，按批次切流量。")
    store.save(updated)

    again = store.load(session.session_id)
    kinds = [item.kind for item in again.history]
    assert kinds[:3] == [HistoryKind.QUESTION, HistoryKind.ANSWER, HistoryKind.QUESTION]
    assert again.history[1].grade is not None


def test_too_long_answer_does_not_save(tmp_path: Path, candidate, job, match) -> None:
    store = SessionStore(tmp_path)
    gw = ScriptedGateway()
    agent = InterviewAgent(gw)
    session = agent.start(candidate, job, match)
    store.save(session)
    before = store.path_for(session.session_id).read_text(encoding="utf-8")

    with pytest.raises(InterviewAnswerTooLongError):
        agent.continue_(session, "测" * (MAX_ANSWER_TOKENS + 1))
    after = store.path_for(session.session_id).read_text(encoding="utf-8")
    assert after == before
    loaded = store.load(session.session_id)
    assert loaded.history[-1].kind is HistoryKind.QUESTION


def test_corrupt_json_raises(tmp_path: Path) -> None:
    store = SessionStore(tmp_path)
    path = tmp_path / "deadbeefcafe.json"
    path.write_text("{not-json", encoding="utf-8")
    with pytest.raises(InterviewError, match="损坏"):
        store.load("deadbeefcafe")


def test_module_helpers_use_given_directory(tmp_path: Path, candidate, job, match) -> None:
    session = InterviewAgent(ScriptedGateway()).start(candidate, job, match)
    save_session(session, directory=tmp_path)
    loaded = load_session(session.session_id, directory=tmp_path)
    assert loaded.session_id == session.session_id
