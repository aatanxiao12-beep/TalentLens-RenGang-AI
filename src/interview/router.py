"""校验模型 next_route，再套硬规则。非法枚举在 Schema 层失败。"""

from __future__ import annotations

from src.domain.interview import (
    HistoryKind,
    InterviewIntent,
    InterviewRoute,
    InterviewSession,
    InterviewStage,
    InterviewStatus,
    _utc_now,
)
from src.domain.match import InterviewTask
from src.interview.scenario import (
    BASIC_MAX_QA_ROUNDS,
    SCENARIO_MAX_QUESTIONS,
    basic_rounds_at_cap,
    can_enter_scenario,
    finish_scenario_stage,
    is_scenario_focus,
    scenario_questions_asked,
    should_divert_to_scenario,
    try_begin_scenario,
)
from src.utils.logger import get_logger

MAX_QUESTIONS_PER_FOCUS = 2
# 模型建议 end 的硬条件：至少完成这么多轮问答（一问一答算一轮）
MIN_QA_ROUNDS = 8

logger = get_logger("interview.route")

# 图条件边仍用 Route 这一名字，与 InterviewRoute 同一套取值
Route = InterviewRoute


def questions_on_focus(session: InterviewSession, focus_name: str | None) -> int:
    """当前方向已经问出的题数（含本轮刚问的那道）。"""
    if not focus_name:
        return 0
    key = focus_name.strip().lower()
    return sum(
        1
        for item in session.history
        if item.kind == HistoryKind.QUESTION and (item.focus_name or "").strip().lower() == key
    )


def unused_foci(session: InterviewSession) -> list[InterviewTask]:
    """基础方向未覆盖列表；情景虚拟焦点不在 interview_tasks 里。"""
    asked = {name.strip().lower() for name in session.foci_asked if name and not is_scenario_focus(name)}
    result: list[InterviewTask] = []
    for task in session.match.interview_tasks:
        key = (task.name or "").strip().lower()
        if key and key not in asked:
            result.append(task)
    return result


def first_focus(session: InterviewSession) -> InterviewTask | None:
    tasks = session.match.interview_tasks
    return tasks[0] if tasks else None


def time_up(session: InterviewSession) -> bool:
    return session.elapsed_minutes >= session.max_duration_minutes


def completed_qa_rounds(session: InterviewSession) -> int:
    """已完成的问答轮数（问、答各算齐才计入）。"""
    questions = sum(1 for item in session.history if item.kind == HistoryKind.QUESTION)
    answers = sum(1 for item in session.history if item.kind == HistoryKind.ANSWER)
    return min(questions, answers)


def can_end(session: InterviewSession) -> bool:
    """未满 MIN_QA_ROUNDS 时，评测模型不能把路由打到 end。人工 end_interview 不受此限。"""
    return completed_qa_rounds(session) >= MIN_QA_ROUNDS


def parse_model_route(suggested: InterviewRoute | str | None) -> InterviewRoute:
    """把模型输出收成枚举。缺省或非法则抛 ValueError，由上层 retry / 记录。"""
    if isinstance(suggested, InterviewRoute):
        return suggested
    text = str(suggested or "").strip().lower().replace("-", "_")
    if not text:
        raise ValueError("模型未给出 next_route")
    try:
        return InterviewRoute(text)
    except ValueError:
        allowed = ", ".join(item.value for item in InterviewRoute)
        raise ValueError(f"非法 next_route={suggested!r}，只能是 {allowed}") from None


def clamp_route(session: InterviewSession, suggested: InterviewRoute) -> InterviewRoute:
    """硬规则：情景两轮、未满 8 轮不能 end、满 8 轮且超时则必须 end、每基础方向最多两题。"""
    leftover = unused_foci(session)
    asked = questions_on_focus(session, session.current_focus_name)
    ended_ok = can_end(session)

    if time_up(session) and ended_ok:
        if session.interview_stage is InterviewStage.SCENARIO:
            finish_scenario_stage(session)
        return InterviewRoute.END

    # —— 情景综合阶段：固定两轮，结束后直接 end ——
    if session.interview_stage is InterviewStage.SCENARIO:
        scen_asked = scenario_questions_asked(session)
        if scen_asked < SCENARIO_MAX_QUESTIONS:
            return InterviewRoute.FOLLOW_UP
        finish_scenario_stage(session)
        return InterviewRoute.END

    # —— 基础满 16 轮：必须情景或结束，不再继续基础 switch/follow_up ——
    if basic_rounds_at_cap(session):
        if can_enter_scenario(session):
            session.pending_scenario = True
            return InterviewRoute.SWITCH
        if not session.scenario_done:
            session.scenario_done = True
        return InterviewRoute.END

    choice = suggested
    if choice == InterviewRoute.END and not ended_ok:
        choice = InterviewRoute.SWITCH if leftover else InterviewRoute.WRAP_UP

    if choice == InterviewRoute.FOLLOW_UP and asked >= MAX_QUESTIONS_PER_FOCUS:
        choice = InterviewRoute.SWITCH if leftover else InterviewRoute.WRAP_UP

    if choice == InterviewRoute.SWITCH and not leftover:
        choice = InterviewRoute.WRAP_UP

    # 基础收尾前切入情景综合（有语料时）；用 pending_scenario 与普通 switch 区分
    session.pending_scenario = False
    if should_divert_to_scenario(session, basic_foci_left=bool(leftover)):
        # 基础满 16 轮在上方已处理；此处：方向扫完必情景，或满 6 轮且 wrap_up
        if not leftover or choice == InterviewRoute.WRAP_UP:
            session.pending_scenario = True
            return InterviewRoute.SWITCH

    if choice == InterviewRoute.WRAP_UP and session.wrapped_up and ended_ok:
        return InterviewRoute.END

    if choice == InterviewRoute.END and not ended_ok:
        return InterviewRoute.WRAP_UP

    return choice


def resolve_route(session: InterviewSession, suggested: InterviewRoute | str | None) -> InterviewRoute:
    """先校验模型输出，再套硬规则。校正时打日志。"""
    parsed = parse_model_route(suggested)
    applied = clamp_route(session, parsed)
    if applied != parsed:
        logger.info(
            "route clamped session=%s model=%s applied=%s asked=%s qa=%s stage=%s time_up=%s",
            session.session_id,
            parsed.value,
            applied.value,
            questions_on_focus(session, session.current_focus_name),
            completed_qa_rounds(session),
            session.interview_stage.value,
            time_up(session),
        )
    return applied


def apply_route(session: InterviewSession, route: InterviewRoute) -> InterviewSession:
    """把校正后的路由写进 intent / focus。end 时标记完成。"""
    session.last_applied_route = route
    now_intent = {
        InterviewRoute.FOLLOW_UP: InterviewIntent.FOLLOW_UP,
        InterviewRoute.SWITCH: InterviewIntent.SWITCH,
        InterviewRoute.WRAP_UP: InterviewIntent.WRAP_UP,
    }
    if route == InterviewRoute.END:
        if session.interview_stage is InterviewStage.SCENARIO:
            finish_scenario_stage(session)
        session.status = InterviewStatus.COMPLETED
        session.completed_at = _utc_now()
        session.updated_at = session.completed_at
        return session

    # clamp 标记的情景切入：选 SCN，intent=open
    if route == InterviewRoute.SWITCH and session.pending_scenario:
        session.pending_scenario = False
        if try_begin_scenario(session):
            session.updated_at = _utc_now()
            return session
        # 未命中则按 wrap_up 收尾
        route = InterviewRoute.WRAP_UP
        session.last_applied_route = route

    session.intent = now_intent[route]
    if route == InterviewRoute.FOLLOW_UP:
        session.follow_ups_on_focus += 1
    elif route == InterviewRoute.SWITCH:
        session.follow_ups_on_focus = 0
        nxt = unused_foci(session)
        if nxt:
            session.current_focus_name = nxt[0].name
            session.current_focus_target = nxt[0].target.value
        else:
            session.current_focus_name = None
            session.current_focus_target = None
    else:
        session.wrapped_up = True
        session.follow_ups_on_focus = 0
        nxt = unused_foci(session)
        if nxt:
            session.current_focus_name = nxt[0].name
            session.current_focus_target = nxt[0].target.value
    session.updated_at = _utc_now()
    return session
