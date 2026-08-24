"""OpenAI 兼容 /audio/transcriptions（通义 Paraformer、Whisper 等）。"""

from __future__ import annotations

import os
from typing import Optional

import httpx

from src.speech.asr import AsrError
from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("speech.openai_asr")


def _config() -> tuple[str, str, str]:
    load_dotenv()
    api_key = (os.getenv("ASR_API_KEY") or "").strip()
    base_url = (os.getenv("ASR_BASE_URL") or "").strip().rstrip("/")
    model = (os.getenv("ASR_MODEL") or "paraformer-v2").strip()
    if not api_key:
        raise AsrError("未配置 ASR_API_KEY")
    if not base_url:
        raise AsrError("未配置 ASR_BASE_URL")
    return api_key, base_url, model


async def transcribe(
    audio_bytes: bytes,
    *,
    filename: str,
    content_type: str,
) -> str:
    if not audio_bytes:
        raise AsrError("音频为空")
    api_key, base_url, model = _config()
    url = f"{base_url}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {api_key}"}
    files = {"file": (filename, audio_bytes, content_type)}
    data = {"model": model}
    timeout = float(os.getenv("ASR_TIMEOUT", "60"))
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, files=files, data=data)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        logger.warning("openai_asr HTTP %s: %s", exc.response.status_code, exc.response.text[:240])
        raise AsrError(f"语音识别失败: HTTP {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise AsrError("语音识别服务无响应") from exc
    text = _extract_text(payload)
    if not text:
        raise AsrError("未识别到有效文字")
    return text


def _extract_text(payload: object) -> str:
    if isinstance(payload, dict):
        raw: Optional[str] = payload.get("text")  # type: ignore[assignment]
        if raw is None and isinstance(payload.get("output"), dict):
            raw = payload["output"].get("text")  # type: ignore[index]
        return (raw or "").strip()
    return ""
