"""面试 LangGraph：prepare → ask；evaluate → route → ask | END。

人答在图外注入。评测须通过 InterviewRoute 校验；未满 8 轮不能 end。
ask 只用会话焦点，出题模型不能改路由。
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from src.domain.grade import grade_is_shallow
from src.domain.interview import (
    HistoryKind,
    InterviewHistoryItem,
    InterviewIntent,
    InterviewRoute,
    InterviewSession,
    InterviewStage,
    InterviewStatus,
    _utc_now,
)
from src.interview.exceptions import InterviewError
from src.interview.llm_steps import evaluate_answer, propose_question
from src.interview.router import apply_route, first_focus, resolve_route
from src.llm.gateway import LLMGateway
from src.utils.logger import get_logger

logger = get_logger("interview.graph")


class InterviewGraphState(TypedDict, total=False):
    session_data: dict[str, Any]
    incoming_answer: str
    route: str


def _load(state: InterviewGraphState) -> InterviewSession:
    return InterviewSession.model_validate(state["session_data"])


def _dump(session: InterviewSession) -> dict[str, Any]:
    return session.model_dump(mode="json")


def build_interview_graph(gateway: LLMGateway):
    """按 gateway 闭包编译图。每次进程可复用同一 compiled graph。"""

    def prepare_node(state: InterviewGraphState) -> InterviewGraphState:
        session = _load(state)
        session.status = InterviewStatus.IN_PROGRESS
        session.intent = InterviewIntent.OPEN
        session.follow_ups_on_focus = 0
        task = first_focus(session)
        if task:
            session.current_focus_name = task.name
            session.current_focus_target = task.target.value
        session.updated_at = _utc_now()
        logger.info("prepare session=%s focus=%s", session.session_id, session.current_focus_name)
        return {"session_data": _dump(session)}

    def ask_node(state: InterviewGraphState) -> InterviewGraphState:
        session = _load(state)
        proposal = propose_question(gateway, session)
        question = proposal.question.strip()
        # 焦点只认会话；出题模型不能改路由
        focus_name = session.current_focus_name
        focus_target = session.current_focus_target
        rag_chunk_id = (
            session.active_scenario.chunk_id
            if session.active_scenario is not None
            and session.interview_stage is InterviewStage.SCENARIO
            else None
        )
        session.history.append(
            InterviewHistoryItem(
                kind=HistoryKind.QUESTION,
                text=question,
                focus_name=focus_name,
                focus_target=focus_target,
                expected_points=list(proposal.expected_points),
                rag_chunk_id=rag_chunk_id,
            )
        )
        session.current_question = question
        session.current_index = max(0, session.question_count() - 1)
        if focus_name:
            key = focus_name.strip().lower()
            asked = {n.strip().lower() for n in session.foci_asked}
            if key not in asked:
                session.foci_asked.append(focus_name)
        session.updated_at = _utc_now()
        logger.info(
            "ask session=%s intent=%s stage=%s focus=%s q=%s points=%s rag=%s",
            session.session_id,
            session.intent.value if session.intent else None,
            session.interview_stage.value,
            focus_name,
            question[:40],
            proposal.expected_points,
            rag_chunk_id,
        )
        return {"session_data": _dump(session), "incoming_answer": ""}

    def evaluate_node(state: InterviewGraphState) -> InterviewGraphState:
        session = _load(state)
        answer = (state.get("incoming_answer") or "").strip()
        session.history.append(InterviewHistoryItem(kind=HistoryKind.ANSWER, text=answer))
        evaluation = evaluate_answer(gateway, session)
        last = session.history[-1]
        last.grade = evaluation.grade
        last.evaluation = evaluation.comment
        last.shallow = grade_is_shallow(evaluation.grade)
        session.last_grade = evaluation.grade
        session.last_eval_note = evaluation.comment
        session.last_shallow = last.shallow
        session.last_model_route = evaluation.next_route
        session.updated_at = _utc_now()
        logger.info(
            "evaluate session=%s grade=%s shallow=%s model_next=%s reason=%s",
            session.session_id,
            evaluation.grade.value,
            last.shallow,
            evaluation.next_route.value,
            evaluation.route_reason,
        )
        return {"session_data": _dump(session)}

    def route_node(state: InterviewGraphState) -> InterviewGraphState:
        session = _load(state)
        try:
            route = resolve_route(session, session.last_model_route)
        except ValueError as exc:
            raise InterviewError(f"评测 next_route 无法校验: {exc}") from exc
        session = apply_route(session, route)
        logger.info(
            "route session=%s model=%s applied=%s",
            session.session_id,
            session.last_model_route.value if session.last_model_route else None,
            route.value,
        )
        return {"session_data": _dump(session), "route": route.value}

    def entry(state: InterviewGraphState) -> str:
        if (state.get("incoming_answer") or "").strip():
            return "evaluate"
        return "prepare"

    def after_route(state: InterviewGraphState) -> str:
        if state.get("route") == InterviewRoute.END.value:
            return "end"
        return "ask"

    graph = StateGraph[InterviewGraphState, None, InterviewGraphState, InterviewGraphState](InterviewGraphState)
    graph.add_node("prepare", prepare_node)
    graph.add_node("ask", ask_node)
    graph.add_node("evaluate", evaluate_node)
    graph.add_node("route", route_node)
    graph.add_conditional_edges(START, entry, {"prepare": "prepare", "evaluate": "evaluate"})
    graph.add_edge("prepare", "ask")
    graph.add_edge("ask", END)
    graph.add_edge("evaluate", "route")
    graph.add_conditional_edges("route", after_route, {"ask": "ask", "end": END})
    return graph.compile()
