"""情景综合阶段：RAG 开则尝试切入、固定两轮、基础面试不检索。"""

from __future__ import annotations

from unittest.mock import patch

from src.domain.interview import (
    ActiveScenario,
    HistoryKind,
    InterviewHistoryItem,
    InterviewRoute,
    InterviewStage,
    create_interview_session,
)
from src.domain.job import RoleFamily
from src.interview.router import apply_route, clamp_route
from src.interview.scenario import (
    BASIC_MAX_QA_ROUNDS,
    BASIC_MIN_QA_BEFORE_SCENARIO,
    SCENARIO_FOCUS_NAME,
    SCENARIO_MAX_QUESTIONS,
)
from src.rag.retrieve import should_retrieve_for_ask


def _fill_rounds(session, n: int, focus: str = "Kubernetes") -> None:
    for i in range(n):
        session.history.append(
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text=f"Q{i+1}？", focus_name=focus)
        )
        session.history.append(InterviewHistoryItem(kind=HistoryKind.ANSWER, text=f"A{i+1}"))
    session.foci_asked = [focus]
    session.current_focus_name = focus


def test_basic_stage_never_retrieves(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.interview_stage = InterviewStage.BASIC
    assert should_retrieve_for_ask(session) is False


def test_wrap_up_diverts_to_scenario_when_ready(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, BASIC_MIN_QA_BEFORE_SCENARIO)
    session.foci_asked = [t.name for t in match.interview_tasks]
    applied = clamp_route(session, InterviewRoute.WRAP_UP)
    assert applied is InterviewRoute.SWITCH
    assert session.pending_scenario is True


@patch("src.interview.scenario.select_scenario_for_session")
def test_apply_begins_scenario_and_forces_two_rounds(mock_select, candidate, job, match) -> None:
    mock_select.return_value = {
        "chunk_id": "SCN-001",
        "scenario_id": "SCN-001",
        "title": "工作流 API 返回 20204",
        "snippet": "error_code=20204 未发布",
        "expected_point_hints": ["发布态", "flow_id"],
        "score": 0.7,
    }
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, BASIC_MIN_QA_BEFORE_SCENARIO)
    session.foci_asked = [t.name for t in match.interview_tasks]
    session.pending_scenario = True
    session = apply_route(session, InterviewRoute.SWITCH)
    assert session.interview_stage is InterviewStage.SCENARIO
    assert session.current_focus_name == SCENARIO_FOCUS_NAME
    assert session.active_scenario is not None
    assert session.active_scenario.chunk_id == "SCN-001"

    session.history.append(
        InterviewHistoryItem(
            kind=HistoryKind.QUESTION,
            text="情景题1？",
            focus_name=SCENARIO_FOCUS_NAME,
            rag_chunk_id="SCN-001",
        )
    )
    session.history.append(InterviewHistoryItem(kind=HistoryKind.ANSWER, text="答1"))
    assert clamp_route(session, InterviewRoute.SWITCH) is InterviewRoute.FOLLOW_UP

    session.history.append(
        InterviewHistoryItem(
            kind=HistoryKind.QUESTION,
            text="情景题2？",
            focus_name=SCENARIO_FOCUS_NAME,
            rag_chunk_id="SCN-001",
        )
    )
    session.history.append(InterviewHistoryItem(kind=HistoryKind.ANSWER, text="答2"))
    assert scenario_questions_count(session) == SCENARIO_MAX_QUESTIONS
    applied = clamp_route(session, InterviewRoute.FOLLOW_UP)
    assert session.scenario_done is True
    assert applied is InterviewRoute.END


def scenario_questions_count(session) -> int:
    return sum(
        1
        for item in session.history
        if item.kind == HistoryKind.QUESTION and item.focus_name == SCENARIO_FOCUS_NAME
    )


@patch("src.interview.scenario.select_scenario_for_session")
def test_no_hit_skips_scenario(mock_select, candidate, job, match) -> None:
    mock_select.return_value = None
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, BASIC_MIN_QA_BEFORE_SCENARIO)
    session.foci_asked = [t.name for t in match.interview_tasks]
    session.pending_scenario = True
    session = apply_route(session, InterviewRoute.SWITCH)
    assert session.scenario_done is True
    assert session.interview_stage is InterviewStage.BASIC
    assert session.active_scenario is None


def test_any_role_family_can_divert_when_rag_on(candidate, job, match) -> None:
    """不按岗位选库：前端岗同样可切入情景（由检索是否命中决定）。"""
    session = create_interview_session(candidate, job, match)
    session.job.role_family = RoleFamily.FRONTEND
    _fill_rounds(session, BASIC_MIN_QA_BEFORE_SCENARIO)
    session.foci_asked = [t.name for t in match.interview_tasks]
    applied = clamp_route(session, InterviewRoute.WRAP_UP)
    assert session.pending_scenario is True
    assert applied is InterviewRoute.SWITCH


def test_session_context_injects_active_scenario(candidate, job, match) -> None:
    from src.interview.context import session_context

    session = create_interview_session(candidate, job, match)
    session.interview_stage = InterviewStage.SCENARIO
    session.current_focus_name = SCENARIO_FOCUS_NAME
    session.active_scenario = ActiveScenario(
        chunk_id="SCN-002",
        title="流式中断",
        snippet="stream timeout",
        expected_point_hints=["首包延迟"],
    )
    ctx = session_context(session)
    assert ctx["rag_ask_mode"] == "scenario_open"
    assert ctx["enterprise_snippets"][0]["chunk_id"] == "SCN-002"


@patch("src.interview.scenario.rag_enabled", return_value=True)
def test_basic_max_sixteen_forces_scenario(_mock_rag, candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, BASIC_MAX_QA_ROUNDS)
    # 仍有未问方向
    session.foci_asked = [match.interview_tasks[0].name]
    applied = clamp_route(session, InterviewRoute.SWITCH)
    assert applied is InterviewRoute.SWITCH
    assert session.pending_scenario is True


@patch("src.interview.scenario.rag_enabled", return_value=False)
def test_basic_max_sixteen_ends_when_rag_off(_mock_rag, candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    _fill_rounds(session, BASIC_MAX_QA_ROUNDS)
    applied = clamp_route(session, InterviewRoute.FOLLOW_UP)
    assert applied is InterviewRoute.END
    assert session.scenario_done is True
