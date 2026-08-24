"""出题 / 评等级：Prompt + JSON + Pydantic。非法 next_route / grade / 要点校验失败并 retry。"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from src.domain.grade import EvidenceGrade
from src.domain.interview import InterviewIntent, InterviewRoute
from src.interview.context import (
    asked_questions,
    follow_up_points_duplicate,
    is_duplicate_question,
    last_qa,
    session_context,
)
from src.interview.exceptions import InterviewError
from src.interview.fallback_ask import fallback_propose_question
from src.interview.router import (
    MAX_QUESTIONS_PER_FOCUS,
    MIN_QA_ROUNDS,
    can_end,
    completed_qa_rounds,
    questions_on_focus,
    time_up,
    unused_foci,
)
from src.interview.scenario import SCENARIO_MAX_QUESTIONS, is_scenario_focus, scenario_questions_asked
from src.interview.schemas import AnswerEvaluation, AskProposal
from src.llm.gateway import LLMGateway, LLMGatewayError
from src.prompts.loader import load_prompt
from src.utils.logger import get_logger

ASK_PROMPT = "interview/ask.md"
EVAL_PROMPT = "interview/evaluate.md"

logger = get_logger("interview.llm")

T = TypeVar("T", bound=BaseModel)


def propose_question(gateway: LLMGateway, session) -> AskProposal:
    """出下一题：system=ask.md，user=精简会话 context。只返回题目和要点。"""
    prompt = load_prompt(ASK_PROMPT)
    asked = asked_questions(session)
    context = session_context(session)
    payload = json.dumps(
        {"context": context, "output_schema": AskProposal.model_json_schema()},
        ensure_ascii=False,
    )

    def _reject_proposal(proposal: AskProposal) -> None:
        # 仅拦原文撞车与 follow_up 要点全复读；switch/open 句式与焦点对齐靠 ask.md，不做硬校验 retry
        if is_duplicate_question(proposal.question, asked):
            raise ValueError("题目与已问列表原文重复")
        if session.intent is InterviewIntent.FOLLOW_UP and follow_up_points_duplicate(
            session, proposal.expected_points
        ):
            raise ValueError("follow_up 的 expected_points 与当前焦点已问要点完全重复")

    try:
        return _invoke_model(
            gateway,
            prompt.body,
            payload,
            AskProposal,
            json_schema_name="ask_proposal",
            temperature=0.4,
            retry_hint=(
                "上次输出未通过校验。请只返回 JSON：question 与 expected_points 必填。"
                "不要与 asked_questions 原文重复；follow_up 至少 1 条新要点。"
                "不要输出焦点或路由。"
            ),
            post_validate=_reject_proposal,
        )
    except InterviewError as exc:
        logger.warning("ask llm failed after retry, using slot fallback: %s", exc)
        return fallback_propose_question(session)


def evaluate_answer(gateway: LLMGateway, session) -> AnswerEvaluation:
    """评最近一答：按该题 expected_points 定五级，并给出 next_route。"""
    prompt = load_prompt(EVAL_PROMPT)
    qa = last_qa(session)
    leftover = unused_foci(session)
    asked = questions_on_focus(session, session.current_focus_name)
    in_scenario = is_scenario_focus(session.current_focus_name)
    scen_asked = scenario_questions_asked(session) if in_scenario else 0
    can_follow = (
        (scen_asked < SCENARIO_MAX_QUESTIONS)
        if in_scenario
        else (asked < MAX_QUESTIONS_PER_FOCUS)
    )
    payload = json.dumps(
        {
            "question": qa.question,
            "answer": qa.answer,
            "expected_points": qa.expected_points,
            "focus_name": session.current_focus_name,
            "interview_stage": session.interview_stage.value,
            "framework": {
                "max_questions_per_focus": (
                    SCENARIO_MAX_QUESTIONS if in_scenario else MAX_QUESTIONS_PER_FOCUS
                ),
                "questions_on_current_focus": asked,
                "can_follow_up": can_follow,
                "scenario_rounds_done": scen_asked if in_scenario else None,
                "scenario_max_rounds": SCENARIO_MAX_QUESTIONS if in_scenario else None,
                "elapsed_minutes": session.elapsed_minutes,
                "max_duration_minutes": session.max_duration_minutes,
                "time_up": time_up(session),
                "unused_focus_names": [task.name for task in leftover],
                "min_qa_rounds": MIN_QA_ROUNDS,
                "completed_qa_rounds": completed_qa_rounds(session),
                "can_end": can_end(session),
                "allowed_next_routes": [
                    item.value
                    for item in InterviewRoute
                    if item != InterviewRoute.END or can_end(session)
                ],
                "allowed_grades": [item.value for item in EvidenceGrade],
            },
            "output_schema": AnswerEvaluation.model_json_schema(),
        },
        ensure_ascii=False,
    )
    return _invoke_model(
        gateway,
        prompt.body,
        payload,
        AnswerEvaluation,
        json_schema_name="answer_evaluation",
        temperature=0,
        retry_hint=(
            "上次输出无法通过 AnswerEvaluation Schema。请只返回 JSON。"
            " next_route 只能是 follow_up、switch、wrap_up、end 之一；"
            " grade 只能是 none、shallow、partial、clear、verified；"
            " 按 expected_points 覆盖情况定级，不要另编要点；"
            " 未满 8 轮问答时不要输出 end。"
        ),
    )


def _invoke_model(
    gateway: LLMGateway,
    system: str,  # Prompt 正文，作 system 消息
    user: str,  # 本轮材料 JSON，作第一条 user 消息
    model: type[T],  # 输出 Pydantic 类（AskProposal / AnswerEvaluation），不是 LLM 型号
    *,
    json_schema_name: str,  # Gateway 结构化输出名，假 Gateway 按此吐 JSON
    temperature: float,
    retry_hint: str,  # 仅第一次失败后追加的第二条 user，第一次请求没有这段
    post_validate: Callable[[T], None] | None = None,  # Schema 通过后再校验；失败同样 retry
) -> T:
    """调一次模型并把 JSON 收成 model；校验失败再带 hint 重试一次，不再默改写。"""
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    try:
        return _call(gateway, messages, model, json_schema_name, temperature, post_validate)
    except (LLMGatewayError, ValueError, ValidationError) as exc:
        logger.warning("interview llm first attempt failed: %s", exc)
        retry = messages + [{"role": "user", "content": retry_hint}]
        try:
            return _call(gateway, retry, model, json_schema_name, temperature, post_validate)
        except (LLMGatewayError, ValueError, ValidationError) as exc2:
            raise InterviewError(f"面试模型调用失败: {exc2}") from exc2


def _call(
    gateway: LLMGateway,
    messages: list[dict[str, str]],
    model: type[T],  # 同上，用来 parse JSON
    json_schema_name: str,
    temperature: float,
    post_validate: Callable[[T], None] | None = None,
) -> T:
    """单次 invoke：抽 JSON → 只留 model 字段 → 校验 → 可选 post_validate。"""
    response = gateway.invoke(
        messages,
        temperature=temperature,
        json_schema=model.model_json_schema(),
        json_schema_name=json_schema_name,
    )
    data = _loads_json_object(response.content)
    allowed = set(model.model_fields)
    data = {key: value for key, value in data.items() if key in allowed}
    parsed = model.model_validate(data)
    if post_validate is not None:
        post_validate(parsed)
    return parsed


def _loads_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("模型未返回 JSON 对象")
    return data
