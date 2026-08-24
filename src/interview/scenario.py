"""情景综合阶段：固定两轮、一条 SCN 线程；基础面试不走此模块。"""

from __future__ import annotations

from src.domain.interview import (
    ActiveScenario,
    HistoryKind,
    InterviewIntent,
    InterviewSession,
    InterviewStage,
)
from src.rag.retrieve import rag_enabled, select_scenario_for_session
from src.utils.logger import get_logger

# 虚拟焦点：不占用 interview_tasks 的「每方向最多 2 题」之外的配额语义，自管 2 题
SCENARIO_FOCUS_NAME = "情景综合"
SCENARIO_FOCUS_TARGET = "scenario"
SCENARIO_MAX_QUESTIONS = 2
# 基础阶段至少完成这么多轮后，才允许在仍有剩余方向时因 wrap/end 切入情景
BASIC_MIN_QA_BEFORE_SCENARIO = 6
# 基础阶段问答上限；满后必须切入情景（有 RAG）或直接结束，不再出基础题
BASIC_MAX_QA_ROUNDS = 16

logger = get_logger("interview.scenario")


def is_scenario_focus(name: str | None) -> bool:
    return (name or "").strip() == SCENARIO_FOCUS_NAME


def scenario_questions_asked(session: InterviewSession) -> int:
    return sum(
        1
        for item in session.history
        if item.kind == HistoryKind.QUESTION and is_scenario_focus(item.focus_name)
    )


def can_enter_scenario(session: InterviewSession) -> bool:
    """基础阶段是否具备切入情景综合的条件（尚未选 SCN）。"""
    if session.interview_stage is not InterviewStage.BASIC:
        return False
    if session.scenario_done or session.active_scenario is not None:
        return False
    if not rag_enabled():
        return False
    return True


def should_divert_to_scenario(
    session: InterviewSession,
    *,
    basic_foci_left: bool,
    completed_qa: int | None = None,
) -> bool:
    """
    硬规则：基础满 BASIC_MAX 必须情景；方向扫完必情景；或满 BASIC_MIN 且模型收尾。
    超时强制结束由 router 先行处理，此处不拦截。
    """
    if not can_enter_scenario(session):
        return False
    qa = completed_qa if completed_qa is not None else _completed_qa(session)
    if qa >= BASIC_MAX_QA_ROUNDS:
        return True
    if not basic_foci_left:
        return True
    return qa >= BASIC_MIN_QA_BEFORE_SCENARIO


def basic_rounds_at_cap(session: InterviewSession) -> bool:
    """基础阶段是否已达问答上限（不含情景题）。"""
    if session.interview_stage is not InterviewStage.BASIC:
        return False
    return _completed_qa(session) >= BASIC_MAX_QA_ROUNDS


def _completed_qa(session: InterviewSession) -> int:
    questions = sum(1 for item in session.history if item.kind == HistoryKind.QUESTION)
    answers = sum(1 for item in session.history if item.kind == HistoryKind.ANSWER)
    return min(questions, answers)

def try_begin_scenario(session: InterviewSession) -> bool:
    """
    选一条 SCN 并进入情景阶段。失败则标记 scenario_done（跳过），返回 False。
    """
    snippet = select_scenario_for_session(session)
    if not snippet:
        session.scenario_done = True
        session.active_scenario = None
        logger.info(
            "scenario skipped session=%s reason=no_hit",
            session.session_id,
        )
        return False

    session.active_scenario = ActiveScenario(
        chunk_id=str(snippet.get("chunk_id") or ""),
        scenario_id=snippet.get("scenario_id"),
        title=snippet.get("title"),
        snippet=str(snippet.get("snippet") or ""),
        expected_point_hints=list(snippet.get("expected_point_hints") or []),
        score=float(snippet["score"]) if snippet.get("score") is not None else None,
    )
    if not session.active_scenario.chunk_id or not session.active_scenario.snippet:
        session.scenario_done = True
        session.active_scenario = None
        return False

    session.interview_stage = InterviewStage.SCENARIO
    session.intent = InterviewIntent.OPEN
    session.current_focus_name = SCENARIO_FOCUS_NAME
    session.current_focus_target = SCENARIO_FOCUS_TARGET
    session.follow_ups_on_focus = 0
    logger.info(
        "scenario begin session=%s chunk=%s title=%s",
        session.session_id,
        session.active_scenario.chunk_id,
        session.active_scenario.title,
    )
    return True


def finish_scenario_stage(session: InterviewSession) -> None:
    """两轮情景结束后标记完成，回到可收尾状态。"""
    session.scenario_done = True
    session.interview_stage = InterviewStage.BASIC
    session.follow_ups_on_focus = 0
    logger.info("scenario done session=%s", session.session_id)
