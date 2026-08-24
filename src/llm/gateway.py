"""TalentLens LLM 统一入口。

所有 Agent 必须经此调用模型。
只支持 OpenAI 兼容的 Chat Completions（DeepSeek / 通义 / 智谱 / vLLM 等协议兼容即可）。

刻意不做：Anthropic/Gemini 适配器、流式、Function Calling。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError

from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("llm")


class LLMGatewayError(Exception):
    """配置缺失、网络失败或模型返回空内容。"""


@dataclass
class LLMResponse:
    """一次调用的文本结果与计量信息。"""

    content: str
    model: str
    usage: Dict[str, int] = field(default_factory=dict)
    latency_ms: int = 0
    raw_id: Optional[str] = None

    def __str__(self) -> str:
        return self.content


class LLMGateway:
    """Chat Completions 唯一入口。

    配置优先级：构造参数 > 环境变量
    LLM_MODEL_ID / LLM_API_KEY / LLM_BASE_URL / LLM_TIMEOUT
    也兼容 OPENAI_*。
    """

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        timeout: Optional[int] = None,
        max_retries: int = 1,
    ) -> None:
        load_dotenv()
        self.model = model or os.getenv("LLM_MODEL_ID") or os.getenv("OPENAI_MODEL")
        self.api_key = api_key or os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url or os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout if timeout is not None else int(os.getenv("LLM_TIMEOUT", "60"))
        self.max_retries = max_retries

        if not self.model:
            raise LLMGatewayError("缺少模型名：传入 model 或设置 LLM_MODEL_ID / OPENAI_MODEL")
        if not self.api_key:
            raise LLMGatewayError("缺少 API Key：传入 api_key 或设置 LLM_API_KEY / OPENAI_API_KEY")
        if not self.base_url:
            raise LLMGatewayError("缺少 base_url：传入 base_url 或设置 LLM_BASE_URL / OPENAI_BASE_URL")

        # 传 float，不传 httpx.Timeout：OpenAI 存根绑定的 Timeout 与项目 httpx 不是同一类型
        self._client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=float(self.timeout),
            max_retries=self.max_retries,
        )

    def _is_deepseek(self) -> bool:
        blob = f"{self.model or ''} {self.base_url or ''}".lower()
        return "deepseek" in blob

    def _supports_json_schema(self) -> bool:
        """厂商是否走 Structured Outputs。DeepSeek 只接受 json_object；可用 LLM_JSON_SCHEMA 强制。"""
        flag = (os.getenv("LLM_JSON_SCHEMA") or "").strip().lower()
        if flag in {"1", "true", "yes"}:
            return True
        if flag in {"0", "false", "no"}:
            return False
        if self._is_deepseek():
            return False
        blob = (self.base_url or "").lower()
        return "openai.com" in blob or "azure" in blob

    def invoke(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
        json_schema: Optional[Dict[str, Any]] = None,
        json_schema_name: str = "response",
        **kwargs: Any,
    ) -> LLMResponse:
        """非流式调用。

        json_schema 在厂商支持时用 Structured Outputs；否则与 json_mode 一样走 json_object，
        Schema 仍由上层 Pydantic 校验。
        """
        params: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
        }
        tokens = self.max_tokens if max_tokens is None else max_tokens
        if tokens is not None:
            params["max_tokens"] = tokens
        format_name = "text"
        if json_schema is not None or json_mode:
            params["response_format"] = _json_response_format(
                json_schema, json_schema_name, use_schema=self._supports_json_schema()
            )
            format_name = params["response_format"]["type"]
            # V4 默认 thinking：推理先吃光 max_tokens，content 经常为空
            if self._is_deepseek() and "extra_body" not in kwargs:
                params["extra_body"] = {"thinking": {"type": "disabled"}}
        params.update(kwargs)

        logger.info(
            "llm request model=%s timeout=%ss json_format=%s thinking=%s",
            self.model,
            self.timeout,
            format_name,
            (params.get("extra_body") or {}).get("thinking"),
        )
        started = time.perf_counter()
        try:
            completion = self._client.chat.completions.create(**params)
        except APIError as exc:
            if _is_unsupported_json_schema(exc) and params.get("response_format", {}).get("type") == "json_schema":
                logger.warning("json_schema 不被当前接口支持，回退 json_object: %s", exc)
                params["response_format"] = {"type": "json_object"}
                format_name = "json_object"
                try:
                    completion = self._client.chat.completions.create(**params)
                except (APIConnectionError, APITimeoutError, RateLimitError, APIError) as exc2:
                    logger.warning("LLM call failed: %s", exc2)
                    raise LLMGatewayError(f"LLM 调用失败: {exc2}") from exc2
            else:
                logger.warning("LLM call failed: %s", exc)
                raise LLMGatewayError(f"LLM 调用失败: {exc}") from exc
        except (APIConnectionError, APITimeoutError, RateLimitError) as exc:
            logger.warning("LLM call failed: %s", exc)
            raise LLMGatewayError(f"LLM 调用失败: {exc}") from exc

        latency_ms = int((time.perf_counter() - started) * 1000)
        choice = completion.choices[0] if completion.choices else None
        message = choice.message if choice is not None else None
        content = message_text(message)
        usage = _usage_dict(completion.usage)
        finish = getattr(choice, "finish_reason", None) if choice is not None else None
        logger.info(
            "llm invoke model=%s latency_ms=%s finish=%s tokens=%s",
            completion.model or self.model,
            latency_ms,
            finish,
            usage,
        )
        if not content:
            raise LLMGatewayError(
                f"LLM 返回空内容 finish_reason={finish} usage={usage}"
            )

        return LLMResponse(
            content=content,
            model=completion.model or self.model,
            usage=usage,
            latency_ms=latency_ms,
            raw_id=completion.id,
        )


def message_text(message: Any) -> str:
    """取出最终文本。思考模型可能把答案放在 reasoning_content。"""
    if message is None:
        return ""
    text = (getattr(message, "content", None) or "").strip()
    if text:
        return text
    extra = getattr(message, "reasoning_content", None)
    if extra:
        return str(extra).strip()
    extras = getattr(message, "model_extra", None) or {}
    if isinstance(extras, dict):
        for key in ("reasoning_content", "reasoning"):
            value = extras.get(key)
            if value:
                return str(value).strip()
    return ""


def _usage_dict(usage: Any) -> Dict[str, int]:
    if usage is None:
        return {}
    data = {
        "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
        "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
        "total_tokens": getattr(usage, "total_tokens", 0) or 0,
    }
    details = getattr(usage, "completion_tokens_details", None)
    reasoning = getattr(details, "reasoning_tokens", None) if details is not None else None
    if reasoning:
        data["reasoning_tokens"] = reasoning
    return data


def _json_response_format(
    schema: Optional[Dict[str, Any]],
    name: str,
    *,
    use_schema: bool,
) -> Dict[str, Any]:
    if schema is not None and use_schema:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": name[:64] or "response",
                "schema": schema,
                "strict": False,
            },
        }
    return {"type": "json_object"}


def _is_unsupported_json_schema(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "json_schema" in text or "this response_format type is unavailable" in text


def create_gateway(**kwargs: Any) -> LLMGateway:
    """按环境变量构造默认 Gateway。"""
    return LLMGateway(**kwargs)
