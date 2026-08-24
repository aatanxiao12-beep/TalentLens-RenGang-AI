"""出题失败后的 intent 填槽降级。"""

from __future__ import annotations

import json

import pytest

from src.domain.interview import (
    HistoryKind,
    InterviewHistoryItem,
    InterviewIntent,
    create_interview_session,
)
from src.domain.job import RoleFamily
from src.interview import continue_interview, start_interview
from src.interview.exceptions import InterviewError
from src.interview.fallback_ask import RoleLens, fallback_propose_question, role_lens
from tests.fakes import ScriptedGateway

_BAD_ASK = "not-json"


def _session(candidate, job, match, *, intent=InterviewIntent.OPEN, focus="Kubernetes"):
    session = create_interview_session(candidate, job, match)
    session.intent = intent
    session.current_focus_name = focus
    session.current_focus_target = "covered_must"
    return session


def test_role_lens_maps_it_families(candidate, job, match) -> None:
    session = _session(candidate, job, match)
    assert role_lens(session) is RoleLens.ENGINEERING
    session.job.role_family = RoleFamily.ALGORITHM
    assert role_lens(session) is RoleLens.ALGORITHM
    session.job.role_family = RoleFamily.PRODUCT
    assert role_lens(session) is RoleLens.PRODUCT


def test_open_fallback_fills_focus_for_engineering(candidate, job, match) -> None:
    session = _session(candidate, job, match, focus="Kubernetes")
    proposal = fallback_propose_question(session)
    assert "Kubernetes" in proposal.question
    assert 2 <= len(proposal.expected_points) <= 3
    assert "落地" in proposal.question or "亲手做" in proposal.question


def test_open_fallback_uses_probe_when_present(candidate, job, match) -> None:
    session = _session(candidate, job, match, focus="滚动发布")
    proposal = fallback_propose_question(session)
    assert "滚动发布" in proposal.question
    assert "切流量" in proposal.question
    assert proposal.expected_points[0] == "切流量"


def test_follow_up_fallback_uses_uncovered_point(candidate, job, match) -> None:
    session = _session(candidate, job, match, intent=InterviewIntent.FOLLOW_UP)
    session.history = [
        InterviewHistoryItem(
            kind=HistoryKind.QUESTION,
            text="你当时滚动发布怎么切流量？",
            focus_name="Kubernetes",
            expected_points=["批次怎么切", "看哪些指标", "失败怎么回滚"],
        ),
        InterviewHistoryItem(kind=HistoryKind.ANSWER, text="我们用过 K8s，大概就是分批发。"),
    ]
    proposal = fallback_propose_question(session)
    assert "批次怎么切" in proposal.question
    assert proposal.expected_points[0] == "批次怎么切"


def test_algorithm_and_product_wording(candidate, job, match) -> None:
    session = _session(candidate, job, match, focus="推荐模型")
    session.job.role_family = RoleFamily.ALGORITHM
    algo = fallback_propose_question(session)
    assert "指标" in algo.question or "复现" in algo.question
    session.job.role_family = RoleFamily.PRODUCT
    session.current_focus_name = "需求优先级"
    product = fallback_propose_question(session)
    assert "需求" in product.question or "取舍" in product.question


def test_fallback_skips_duplicate_variant(candidate, job, match) -> None:
    session = _session(candidate, job, match)
    first = fallback_propose_question(session)
    session.history.append(
        InterviewHistoryItem(kind=HistoryKind.QUESTION, text=first.question, focus_name="Kubernetes")
    )
    second = fallback_propose_question(session)
    assert second.question != first.question
    assert "Kubernetes" in second.question


def test_start_uses_fallback_after_ask_llm_fails_twice(candidate, job, match) -> None:
    gw = ScriptedGateway(queued={"ask_proposal": [_BAD_ASK, _BAD_ASK]})
    session = start_interview(candidate, job, match, gateway=gw)
    assert session.awaiting_answer() is True
    assert session.current_focus_name == "Kubernetes"
    assert "Kubernetes" in (session.current_question or "")
    assert session.history[0].expected_points
    assert len(gw.calls) == 2


def test_continue_follow_up_can_fallback(candidate, job, match) -> None:
    gw = ScriptedGateway(
        queued={
            "ask_proposal": [
                json.dumps(
                    {
                        "question": "你当时滚动发布怎么切流量？",
                        "expected_points": ["批次怎么切", "看哪些指标"],
                    },
                    ensure_ascii=False,
                ),
                _BAD_ASK,
                _BAD_ASK,
            ],
            "answer_evaluation": [
                json.dumps(
                    {
                        "grade": "shallow",
                        "comment": "偏浅",
                        "next_route": "follow_up",
                    },
                    ensure_ascii=False,
                )
            ],
        }
    )
    session = start_interview(candidate, job, match, gateway=gw)
    session = continue_interview(session, "我们用过 K8s，大概就是分批发。", gateway=gw)
    assert session.status.value == "in_progress"
    assert session.awaiting_answer() is True
    assert "批次怎么切" in (session.current_question or "")


def test_evaluate_failure_does_not_use_question_fallback(candidate, job, match) -> None:
    gw = ScriptedGateway(queued={"answer_evaluation": [_BAD_ASK, _BAD_ASK]})
    session = start_interview(candidate, job, match, gateway=gw)
    with pytest.raises(InterviewError, match="面试模型调用失败"):
        continue_interview(session, "按批次切流量并看错误率。", gateway=gw)
    assert session.history[-1].kind is HistoryKind.QUESTION
