"""出题上下文工程：精简画像、近轮原文、早轮省略、单答拦截。"""

from __future__ import annotations

import pytest

from src.domain.grade import EvidenceGrade
from src.domain.interview import HistoryKind, InterviewHistoryItem, InterviewIntent, create_interview_session
from src.interview.context import (
    MAX_ANSWER_TOKENS,
    estimate_tokens,
    focus_keyword_in_question,
    follow_up_points_duplicate,
    guard_incoming_answer,
    is_duplicate_question,
    last_qa,
    open_proposal_invalid,
    session_context,
    switch_points_duplicate_last,
    switch_question_invalid,
)
from src.interview.exceptions import InterviewAnswerTooLongError, InterviewError


def test_session_context_drops_contact_and_jd(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.current_question = "开场题？"
    session.current_focus_name = match.interview_tasks[0].name
    ctx = session_context(session)
    assert "email" not in (ctx["candidate"].get("basic_info") or {})
    assert "social_links" not in ctx["candidate"]
    assert "source_jd" not in ctx["job"]
    assert ctx["current_focus_name"] == match.interview_tasks[0].name
    assert ctx["current_focus_task"] is not None
    assert ctx["current_focus_task"]["name"] == match.interview_tasks[0].name
    assert ctx["points_already_on_focus"] == []
    assert ctx["interview_tasks"]
    assert ctx["asked_questions"] == []


def test_follow_up_points_duplicate_detects_repeat(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.current_focus_name = "Kubernetes"
    session.history.append(
        InterviewHistoryItem(
            kind=HistoryKind.QUESTION,
            text="怎么切流量？",
            focus_name="Kubernetes",
            expected_points=["批次怎么切", "看哪些指标", "失败怎么回滚"],
        )
    )
    assert follow_up_points_duplicate(session, ["批次怎么切", "看哪些指标", "失败怎么回滚"]) is True
    assert follow_up_points_duplicate(session, ["失败怎么回滚", "探针怎么配", "灰度策略"]) is False


def test_session_context_lists_asked_questions(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.history.extend(
        [
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="怎么切流量？", focus_name="Kubernetes"),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="按批次切。"),
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="失败怎么回滚？", focus_name="Kubernetes"),
        ]
    )
    ctx = session_context(session)
    assert ctx["asked_questions"] == ["怎么切流量？", "失败怎么回滚？"]


def test_last_qa_returns_latest_pair(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.history.extend(
        [
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="第一题？", focus_name="Kubernetes"),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="第一答"),
            InterviewHistoryItem(
                kind=HistoryKind.QUESTION,
                text="第二题？",
                focus_name="滚动发布",
                expected_points=["批次怎么切", "失败怎么回滚"],
            ),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="第二答"),
        ]
    )
    qa = last_qa(session)
    assert qa.question == "第二题？"
    assert qa.answer == "第二答"
    assert qa.expected_points == ["批次怎么切", "失败怎么回滚"]


def test_is_duplicate_question_ignores_punctuation() -> None:
    asked = ["你当时滚动发布是怎么切流量的？"]
    assert is_duplicate_question("你当时滚动发布是怎么切流量的", asked) is True
    assert is_duplicate_question("切流量失败后你怎么回滚？", asked) is False


def test_session_context_keeps_recent_answers_omits_earlier(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    for i in range(3):
        session.history.append(
            InterviewHistoryItem(
                kind=HistoryKind.QUESTION,
                text=f"第{i+1}题？",
                focus_name="Kubernetes",
                expected_points=["具体做法", "结果或取舍"],
            )
        )
        session.history.append(
            InterviewHistoryItem(
                kind=HistoryKind.ANSWER,
                text=f"第{i+1}答原文要保留或省略。",
                grade=EvidenceGrade.PARTIAL,
                evaluation="有事实",
            )
        )
    ctx = session_context(session)
    assert "history" not in ctx
    assert ctx["asked_questions"] == ["第1题？", "第2题？", "第3题？"]
    assert len(ctx["earlier_turns"]) == 1
    assert ctx["earlier_turns"][0]["question"] == "第1题？"
    assert ctx["earlier_turns"][0]["answer_omitted"] is True
    assert "answer" not in ctx["earlier_turns"][0]
    assert ctx["earlier_turns"][0]["grade"] == "partial"
    assert [row["question"] for row in ctx["recent_turns"]] == ["第2题？", "第3题？"]
    assert ctx["recent_turns"][0]["answer"] == "第2答原文要保留或省略。"
    assert ctx["recent_turns"][1]["answer"] == "第3答原文要保留或省略。"


def test_guard_incoming_answer_rejects_empty_and_too_long() -> None:
    with pytest.raises(InterviewError, match="不能为空"):
        guard_incoming_answer("   ")
    assert guard_incoming_answer("按批次切流量。") == "按批次切流量。"
    assert estimate_tokens("测" * 10) == 10
    bomb = "测" * (MAX_ANSWER_TOKENS + 1)
    with pytest.raises(InterviewAnswerTooLongError, match="过长"):
        guard_incoming_answer(bomb)


def test_switch_question_rejects_leading_phrase_and_missing_focus(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.intent = InterviewIntent.SWITCH
    session.current_focus_name = "多智能体协作"
    assert switch_question_invalid(session, "你刚才提到 MCP，那子代理怎么通信？") is not None
    assert switch_question_invalid(session, "在 GeoStandard 里你怎么部署的？") is not None
    assert switch_question_invalid(session, "多智能体场景里，子代理之间怎么分工和通信？") is None


def test_focus_keyword_in_question_splits_tokens() -> None:
    assert focus_keyword_in_question("Agent Framework 使用深度", "LangGraph 里你怎么扩展节点？") is False
    assert focus_keyword_in_question("Agent Framework 使用深度", "Agent Framework 里你改过哪些状态？") is True
    assert focus_keyword_in_question("MCP 服务开发", "MCP 工具是怎么注册的？") is True


def test_switch_points_duplicate_last(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.history.extend(
        [
            InterviewHistoryItem(
                kind=HistoryKind.QUESTION,
                text="上一题",
                focus_name="数据构造",
                expected_points=["A", "B", "C"],
            ),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="答"),
        ]
    )
    assert switch_points_duplicate_last(session, ["A", "B", "C"]) is True
    assert switch_points_duplicate_last(session, ["权限模型", "鉴权流程"]) is False


def test_open_proposal_invalid_limits_points() -> None:
    assert open_proposal_invalid(["是否亲手做过", "核心职责"]) is None
    assert open_proposal_invalid(["a", "b", "c"]) is not None


def test_session_context_switch_weakens_recent_turns(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.intent = InterviewIntent.SWITCH
    session.current_focus_name = "上下文管理"
    session.history.extend(
        [
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="题1", focus_name="MCP"),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="很长的上一答原文"),
        ]
    )
    ctx = session_context(session)
    assert "switch_ask_note" in ctx
    assert "resume_projects_for_focus" in ctx
    assert ctx["recent_turns"][0].get("answer_omitted") is True
    assert "answer" not in ctx["recent_turns"][0]


def test_session_context_open_has_note(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.intent = InterviewIntent.OPEN
    session.current_focus_name = match.interview_tasks[0].name
    ctx = session_context(session)
    assert "open_ask_note" in ctx
