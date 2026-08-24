"""岗位画像 Agent：岗位名称 + JD 文本 → JobProfile。

不切章节、不用正则抽字段。模型一次输出 JSON，代码只做 Schema 校验。
"""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import ValidationError

from src.domain.job import JobProfile, JobProfileDraft
from src.job.exceptions import EmptyJobInputError, JobProfileError
from src.llm.gateway import LLMGateway, LLMGatewayError, create_gateway
from src.prompts.loader import load_prompt
from src.utils.logger import get_logger

PROMPT_FILE = "job/job_profiler.md"

logger = get_logger("job")


class JobProfiler:
    """LLM 编译岗位画像。温度 0。Schema 失败 retry 1 次。"""

    def __init__(self, gateway: LLMGateway) -> None:
        self.gateway = gateway
        self.prompt = load_prompt(PROMPT_FILE)

    def compile(self, title: str, description: str) -> JobProfile:
        """title / description 为调用方传入的字符串，不做文件解析。"""
        title = (title or "").strip()
        description = (description or "").strip()
        if not title:
            raise EmptyJobInputError("岗位名称不能为空")
        if not description:
            raise EmptyJobInputError("岗位描述不能为空")

        messages = [
            {"role": "system", "content": self.prompt.body},
            {"role": "user", "content": _user_payload(title, description)},
        ]
        try:
            draft = self._call(messages, title)
        except (LLMGatewayError, ValueError, ValidationError) as exc:
            logger.warning("job profiler first attempt failed: %s", exc)
            retry = messages + [
                {
                    "role": "user",
                    "content": (
                        "上次输出无法通过 JobProfileDraft Schema。"
                        "请只返回合法 JSON 对象，枚举值必须是 schema 中的字符串，不要 Markdown。"
                    ),
                }
            ]
            try:
                draft = self._call(retry, title)
            except (LLMGatewayError, ValueError, ValidationError) as exc2:
                raise JobProfileError(f"岗位画像编译失败: {exc2}") from exc2

        return JobProfile(
            **draft.model_dump(),
            source_title=title,
            source_jd=description,
        )

    def _call(self, messages: list[dict[str, str]], title: str) -> JobProfileDraft:
        response = self.gateway.invoke(messages, temperature=0, json_mode=True)
        data = _loads_json_object(response.content)
        data = _keep_draft_fields(data)
        if not str(data.get("title") or "").strip():
            data["title"] = title
        return JobProfileDraft.model_validate(data)


def _user_payload(title: str, description: str) -> str:
    return json.dumps(
        {
            "job_title": title,
            "job_description": description,
            "output_schema": JobProfileDraft.model_json_schema(),
        },
        ensure_ascii=False,
    )


def _loads_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("模型未返回 JSON 对象")
    return data


def _keep_draft_fields(data: dict[str, Any]) -> dict[str, Any]:
    """丢掉 schema 外的键，避免模型多写 reasoning 导致校验失败。"""
    allowed = set[str](JobProfileDraft.model_fields)
    return {key: value for key, value in data.items() if key in allowed}


def parse_job(
    title: str,
    description: str,
    *,
    gateway: Optional[LLMGateway] = None,
) -> JobProfile:
    """岗位画像唯一对外接口。未配置 LLM 时抛 JobProfileError。"""
    try:
        llm = gateway if gateway is not None else create_gateway(temperature=0, max_tokens=8192)
    except LLMGatewayError as exc:
        raise JobProfileError(f"未配置 LLM，无法编译岗位画像: {exc}") from exc
    return JobProfiler(llm).compile(title, description)
