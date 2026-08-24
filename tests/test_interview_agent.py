"""面试 Agent 图节奏：假 Gateway 走通 start / continue / end。"""

from __future__ import annotations

import json

import pytest
from unittest.mock import patch

from src.domain.grade import EvidenceGrade
from src.domain.interview import HistoryKind, InterviewStatus
from src.interview import continue_interview, end_interview, start_interview
from src.interview.context import MAX_ANSWER_TOKENS
from src.interview.exceptions import InterviewAnswerTooLongError, InterviewError
from src.interview.router import MIN_QA_ROUNDS
from tests.fakes import ScriptedGateway


def test_start_interview_asks_first_question_on_first_focus(candidate, job, match) -> None:
    gw = ScriptedGateway()
    session = start_interview(candidate, job, match, gateway=gw)
    assert session.status == InterviewStatus.IN_PROGRESS
    assert session.awaiting_answer() is True
    assert session.question_count() == 1
    assert session.history[0].kind == HistoryKind.QUESTION
    assert session.current_focus_name == "Kubernetes"
    assert session.history[0].focus_name == "Kubernetes"
    assert session.history[0].expected_points == ["具体做法", "场景或范围", "结果或取舍"]
    assert session.current_question


def test_ask_ignores_model_focus_and_keeps_session_focus(candidate, job, match) -> None:
    gw = ScriptedGateway(
        queued={
            "ask_proposal": [
                json.dumps(
                    {
                        "question": "你当时滚动发布怎么切流量？",
                        "expected_points": ["批次怎么切", "看哪些指标"],
                        "focus_name": "HACKED",
                        "next_route": "end",
                    },
                    ensure_ascii=False,
                )
            ]
        }
    )
    session = start_interview(candidate, job, match, gateway=gw)
    assert session.current_focus_name == "Kubernetes"
    assert session.history[0].focus_name == "Kubernetes"
    assert "HACKED" not in (session.foci_asked or [])


def test_continue_rejects_empty_and_completed_session(candidate, job, match) -> None:
    gw = ScriptedGateway()
    session = start_interview(candidate, job, match, gateway=gw)
    with pytest.raises(InterviewError):
        continue_interview(session, "   ", gateway=gw)
    ended = end_interview(session)
    with pytest.raises(InterviewError, match="已结束"):
        continue_interview(ended, "再答一次", gateway=gw)


def test_continue_rejects_oversized_answer_before_llm(candidate, job, match) -> None:
    gw = ScriptedGateway()
    session = start_interview(candidate, job, match, gateway=gw)
    calls_before = len(gw.calls)
    with pytest.raises(InterviewAnswerTooLongError):
        continue_interview(session, "测" * (MAX_ANSWER_TOKENS + 1), gateway=gw)
    assert len(gw.calls) == calls_before
    assert session.history[-1].kind == HistoryKind.QUESTION


def test_continue_records_grade_and_asks_next(candidate, job, match) -> None:
    gw = ScriptedGateway()
    session = start_interview(candidate, job, match, gateway=gw)
    session = continue_interview(session, "我用 K8s 做过滚动发布，按批次切流量。", gateway=gw)
    kinds = [item.kind for item in session.history]
    assert kinds[:3] == [HistoryKind.QUESTION, HistoryKind.ANSWER, HistoryKind.QUESTION]
    answer = session.history[1]
    assert answer.grade is EvidenceGrade.CLEAR
    assert answer.shallow is False
    assert session.last_grade is EvidenceGrade.CLEAR
    assert session.last_model_route is not None
    assert session.last_applied_route is not None
    assert session.status == InterviewStatus.IN_PROGRESS
    assert session.history[0].expected_points
    eval_payload = json.loads(
        next(c for c in gw.calls if c["name"] == "answer_evaluation")["messages"][1]["content"]
    )
    assert eval_payload["expected_points"] == session.history[0].expected_points


@patch("src.interview.scenario.rag_enabled", return_value=False)
def test_model_end_is_clamped_until_eight_rounds(_mock_rag, candidate, job, match) -> None:
    always_end = json.dumps(
        {"grade": "shallow", "comment": "偏浅", "next_route": "end"},
        ensure_ascii=False,
    )
    gw = ScriptedGateway(queued={"answer_evaluation": [always_end] * MIN_QA_ROUNDS})
    session = start_interview(candidate, job, match, gateway=gw)
    for i in range(MIN_QA_ROUNDS - 1):
        session = continue_interview(session, f"第{i+1}轮回答，讲了具体步骤。", gateway=gw)
        assert session.status == InterviewStatus.IN_PROGRESS
        assert session.awaiting_answer() is True
    session = continue_interview(session, "第8轮回答，补了指标和回滚。", gateway=gw)
    assert session.status == InterviewStatus.COMPLETED
    assert session.last_applied_route.value == "end"
    assert session.question_count() == MIN_QA_ROUNDS


def test_illegal_next_route_retries_then_succeeds(candidate, job, match) -> None:
    gw = ScriptedGateway(
        queued={
            "answer_evaluation": [
                json.dumps({"grade": "clear", "comment": "ok", "next_route": "continue"}),
                json.dumps(
                    {
                        "grade": "clear",
                        "comment": "有场景",
                        "next_route": "switch",
                    },
                    ensure_ascii=False,
                ),
            ]
        }
    )
    session = start_interview(candidate, job, match, gateway=gw)
    session = continue_interview(session, "我按批次切流量并观察错误率。", gateway=gw)
    assert session.last_model_route.value == "switch"
    assert session.status == InterviewStatus.IN_PROGRESS


def test_illegal_grade_retries_then_succeeds(candidate, job, match) -> None:
    gw = ScriptedGateway(
        queued={
            "answer_evaluation": [
                json.dumps({"grade": "70", "comment": "ok", "next_route": "switch"}),
                json.dumps(
                    {
                        "grade": "clear",
                        "comment": "有场景",
                        "next_route": "switch",
                    },
                    ensure_ascii=False,
                ),
            ]
        }
    )
    session = start_interview(candidate, job, match, gateway=gw)
    session = continue_interview(session, "我按批次切流量并观察错误率。", gateway=gw)
    assert session.last_grade is EvidenceGrade.CLEAR
    assert session.status == InterviewStatus.IN_PROGRESS


def test_end_interview_does_not_call_llm(candidate, job, match) -> None:
    gw = ScriptedGateway()
    session = start_interview(candidate, job, match, gateway=gw)
    calls_before = len(gw.calls)
    ended = end_interview(session)
    assert ended.status == InterviewStatus.COMPLETED
    assert len(gw.calls) == calls_before


def test_missing_expected_points_retries_then_succeeds(candidate, job, match) -> None:
    gw = ScriptedGateway(
        queued={
            "ask_proposal": [
                json.dumps({"question": "你当时滚动发布怎么切流量？"}, ensure_ascii=False),
                json.dumps(
                    {
                        "question": "你当时滚动发布怎么切流量？",
                        "expected_points": ["批次怎么切", "看哪些指标"],
                    },
                    ensure_ascii=False,
                ),
            ]
        }
    )
    session = start_interview(candidate, job, match, gateway=gw)
    assert session.history[0].expected_points == ["批次怎么切", "看哪些指标"]


def test_duplicate_question_retries_then_succeeds(candidate, job, match) -> None:
    first = {
        "question": "你当时滚动发布怎么切流量？",
        "expected_points": ["批次怎么切", "看哪些指标"],
    }
    nxt = {
        "question": "切流量失败后你怎么回滚？",
        "expected_points": ["回滚触发条件", "批次如何撤回"],
    }
    gw = ScriptedGateway(
        queued={
            "ask_proposal": [
                json.dumps(first, ensure_ascii=False),
                json.dumps(first, ensure_ascii=False),
                json.dumps(nxt, ensure_ascii=False),
            ]
        }
    )
    session = start_interview(candidate, job, match, gateway=gw)
    session = continue_interview(session, "按批次切流量并看错误率。", gateway=gw)
    assert session.current_question == nxt["question"]
    assert session.history[-1].expected_points == nxt["expected_points"]
