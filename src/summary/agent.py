"""总结评估 Agent：岗位画像 + 人岗对照 + 面试记忆 → InterviewReport。

一次 JSON，Pydantic 校验；失败 retry 1 次。
"""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import ValidationError

from src.domain.interview import InterviewSession
from src.domain.report import InterviewReport
from src.llm.gateway import LLMGateway, LLMGatewayError, create_gateway
from src.prompts.loader import load_prompt
from src.summary.context import report_context
from src.summary.exceptions import SummaryError
from src.utils.logger import get_logger

PROMPT_FILE = "summary/reporter.md"

logger = get_logger("summary")


class SummaryAgent:
    """面试结束后的评估。温度 0。Schema 失败 retry 1 次。"""

    def __init__(self, gateway: LLMGateway) -> None:
        self.gateway = gateway
        self.prompt = load_prompt(PROMPT_FILE)

    def compile(self, session: InterviewSession) -> InterviewReport:
        payload = json.dumps(
            {
                "context": report_context(session),
                "output_schema": InterviewReport.model_json_schema(),
            },
            ensure_ascii=False,
        )
        messages = [
            {"role": "system", "content": self.prompt.body},
            {"role": "user", "content": payload},
        ]
        try:
            return self._call(messages)
        except (LLMGatewayError, ValueError, ValidationError) as exc:
            logger.warning("summary first attempt failed: %s", exc)
            retry = messages + [
                {
                    "role": "user",
                    "content": (
                        "上次输出无法通过 InterviewReport Schema。"
                        "请只返回 JSON：summary、match_grade、match_comment、radar（4–8 条，grade 为五级）、"
                        "strengths、weaknesses、suggestions。不要 Markdown，不要数字分。"
                    ),
                }
            ]
            try:
                return self._call(retry)
            except (LLMGatewayError, ValueError, ValidationError) as exc2:
                raise SummaryError(f"评估报告生成失败: {exc2}") from exc2

    def _call(self, messages: list[dict[str, str]]) -> InterviewReport:
        response = self.gateway.invoke(
            messages,
            temperature=0,
            json_schema=InterviewReport.model_json_schema(),
            json_schema_name="interview_report",
        )
        data = _loads_json_object(response.content)
        allowed = set(InterviewReport.model_fields)
        data = {key: value for key, value in data.items() if key in allowed}
        return InterviewReport.model_validate(data)


def summarize_interview(
    session: InterviewSession,
    *,
    gateway: Optional[LLMGateway] = None,
) -> InterviewReport:
    """对外接口：一场已结束（或已有问答）的面试 → 评估报告。"""
    try:
        llm = gateway if gateway is not None else create_gateway(temperature=0, max_tokens=4096)
    except LLMGatewayError as exc:
        raise SummaryError(f"未配置 LLM，无法生成评估报告: {exc}") from exc
    return SummaryAgent(llm).compile(session)


def _loads_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("模型未返回 JSON 对象")
    return data
