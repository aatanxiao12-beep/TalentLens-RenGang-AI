"""CLI 恢复入口：--session 读盘后续面，不重新 start。"""

from __future__ import annotations

from pathlib import Path

from src.domain.interview import InterviewStatus
from src.interview.__main__ import _qa_loop, main
from src.interview.agent import InterviewAgent
from src.interview.store import load_session, save_session
from tests.fakes import ScriptedGateway


def test_cli_rejects_both_or_neither() -> None:
    assert main([]) == 2
    assert main(["--session", "abc123def456", "--resume", "x.pdf"]) == 2


def test_cli_missing_session_file() -> None:
    assert main(["--session", "deadbeefcafe"]) == 2


def test_qa_loop_resumes_without_start(monkeypatch, tmp_path: Path, candidate, job, match, capsys) -> None:
    gw = ScriptedGateway()
    agent = InterviewAgent(gw)
    session = agent.start(candidate, job, match)
    save_session(session, directory=tmp_path)
    question = session.current_question
    session_id = session.session_id

    loaded = load_session(session_id, directory=tmp_path)
    assert loaded.awaiting_answer() is True
    assert loaded.current_question == question

    replies = iter(["我用 K8s 做过滚动发布，按批次切流量。", "q"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))
    updated, paused = _qa_loop(agent, loaded, directory=tmp_path)
    assert paused is False
    assert updated.status == InterviewStatus.COMPLETED
    assert updated.history[1].grade is not None
    # 恢复后没有再走 start：第一题题干不变
    assert updated.history[0].text == question
    printed = capsys.readouterr().out
    assert "评测结果" in printed
    assert "面试官:" in printed


def test_qa_loop_pause_keeps_in_progress(monkeypatch, tmp_path: Path, candidate, job, match) -> None:
    gw = ScriptedGateway()
    agent = InterviewAgent(gw)
    session = agent.start(candidate, job, match)
    save_session(session, directory=tmp_path)

    def _interrupt(_prompt: str = "") -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", _interrupt)
    updated, paused = _qa_loop(agent, session, directory=tmp_path)
    assert paused is True
    assert updated.status == InterviewStatus.IN_PROGRESS
    assert updated.awaiting_answer() is True
    again = load_session(session.session_id, directory=tmp_path)
    assert again.status == InterviewStatus.IN_PROGRESS
    assert again.current_question == session.current_question
