"""路由硬规则：枚举校验、满 8 轮才能 end、每方向最多两题。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.domain.interview import HistoryKind, InterviewHistoryItem, InterviewRoute, create_interview_session
from src.interview.router import MIN_QA_ROUNDS, can_end, clamp_route, completed_qa_rounds, parse_model_route, resolve_route
from src.interview.schemas import AnswerEvaluation, AskProposal


def _fill_rounds(session, n: int, focus: str = "Kubernetes") -> None:
    for i in range(n):
        session.history.append(
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text=f"Q{i+1}？", focus_name=focus)
        )
        session.history.append(InterviewHistoryItem(kind=HistoryKind.ANSWER, text=f"A{i+1}"))
    session.foci_asked = [focus]
    session.current_focus_name = focus


def test_parse_model_route_rejects_alias() -> None:
    with pytest.raises(ValueError, match="非法 next_route"):
        parse_model_route("追问")
    with pytest.raises(ValueError, match="非法 next_route"):
        parse_model_route("continue")
    assert parse_model_route("follow_up") is InterviewRoute.FOLLOW_UP


def test_answer_evaluation_rejects_illegal_next_route() -> None:
    with pytest.raises(ValidationError):
        AnswerEvaluation(grade="clear", next_route="continue")
    ok = AnswerEvaluation(grade="clear", comment="有场景", next_route="switch")
    assert ok.next_route is InterviewRoute.SWITCH
    assert ok.grade.value == "clear"


def test_answer_evaluation_rejects_illegal_grade() -> None:
    with pytest.raises(ValidationError):
        AnswerEvaluation(grade="70", comment="ok", next_route="switch")
    with pytest.raises(ValidationError):
        AnswerEvaluation(grade="良好", comment="ok", next_route="switch")


def test_ask_proposal_requires_expected_points() -> None:
    with pytest.raises(ValidationError):
        AskProposal.model_validate({"question": "怎么切流量？"})
    with pytest.raises(ValidationError):
        AskProposal.model_validate({"question": "怎么切流量？", "expected_points": ["只有一条"]})
    proposal = AskProposal.model_validate(
        {
            "question": "怎么切流量？",
            "focus_name": "HACKED",
            "next_route": "end",
            "expected_points": ["批次怎么切", "看哪些指标"],
        }
    )
    assert proposal.question == "怎么切流量？"
    assert proposal.expected_points == ["批次怎么切", "看哪些指标"]
    assert set(proposal.model_dump().keys()) == {"question", "expected_points"}


def test_cannot_end_before_eight_rounds(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, 7)
    assert completed_qa_rounds(session) == 7
    assert can_end(session) is False
    applied = clamp_route(session, InterviewRoute.END)
    assert applied is not InterviewRoute.END


def test_can_end_after_eight_rounds(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, MIN_QA_ROUNDS)
    assert can_end(session) is True
    assert clamp_route(session, InterviewRoute.END) is InterviewRoute.END


def test_time_up_does_not_end_before_eight_rounds(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match, max_duration_minutes=40)
    session.elapsed_minutes = 40
    _fill_rounds(session, 3)
    applied = clamp_route(session, InterviewRoute.FOLLOW_UP)
    assert applied is not InterviewRoute.END


def test_time_up_forces_end_after_eight_rounds(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match, max_duration_minutes=40)
    session.elapsed_minutes = 40
    _fill_rounds(session, MIN_QA_ROUNDS)
    assert clamp_route(session, InterviewRoute.FOLLOW_UP) is InterviewRoute.END


def test_follow_up_clamped_when_focus_has_two_questions(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.current_focus_name = "Kubernetes"
    session.foci_asked = ["Kubernetes"]
    session.history.extend(
        [
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="Q1？", focus_name="Kubernetes"),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="A1"),
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="Q2？", focus_name="Kubernetes"),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="A2"),
        ]
    )
    applied = clamp_route(session, InterviewRoute.FOLLOW_UP)
    assert applied is InterviewRoute.SWITCH


def test_resolve_route_parses_then_clamps(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, 1)
    assert resolve_route(session, "end") is not InterviewRoute.END
