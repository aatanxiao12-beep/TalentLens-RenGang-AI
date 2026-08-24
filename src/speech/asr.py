"""整段音频 → 文本。按 ASR_PROVIDER 分发，与 LLM OpenAI 网关无关。"""

from __future__ import annotations

import os

from src.utils.envfile import load_dotenv


class AsrError(Exception):
    """ASR 配置缺失或上游失败。"""


def _provider() -> str:
    load_dotenv()
    return (os.getenv("ASR_PROVIDER") or "openai_compatible").strip().lower()


async def transcribe_audio(
    audio_bytes: bytes,
    *,
    filename: str = "speech.wav",
    content_type: str = "audio/wav",
) -> str:
    """上传整段音频，返回识别文本。"""
    provider = _provider()
    if provider in ("iflytek", "xfyun", "iflytek_ist"):
        from src.speech.providers.iflytek_ist import transcribe

        return await transcribe(audio_bytes, filename=filename, content_type=content_type)
    if provider in ("iflytek_iat",):
        from src.speech.providers.iflytek_iat import transcribe

        return await transcribe(audio_bytes, filename=filename, content_type=content_type)
    if provider in ("openai_compatible", "openai", "dashscope"):
        from src.speech.providers.openai_compatible import transcribe

        return await transcribe(audio_bytes, filename=filename, content_type=content_type)
    raise AsrError(f"未知 ASR_PROVIDER: {provider}")
