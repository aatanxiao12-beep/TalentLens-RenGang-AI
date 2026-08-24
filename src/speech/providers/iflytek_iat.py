"""讯飞语音听写（流式版）WebSocket：整段音频分帧发送。"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import struct
from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Any
from urllib.parse import urlencode, urlparse

from src.speech.asr import AsrError
from src.speech.wav import pcm16_mono_from_wav
from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("speech.iflytek")

_DEFAULT_HOST = "wss://iat-api.xfyun.cn/v2/iat"
_FRAME_BYTES = 1280  # 16k PCM 约 40ms
_FRAME_INTERVAL = 0.04


def _config() -> tuple[str, str, str, str]:
    load_dotenv()
    app_id = (os.getenv("IFLYTEK_APP_ID") or os.getenv("XFYUN_APP_ID") or "").strip()
    api_key = (os.getenv("IFLYTEK_API_KEY") or os.getenv("XFYUN_API_KEY") or "").strip()
    api_secret = (
        os.getenv("IFLYTEK_API_SECRET") or os.getenv("XFYUN_API_SECRET") or ""
    ).strip()
    host = (os.getenv("IFLYTEK_IAT_URL") or _DEFAULT_HOST).strip()
    if not app_id or not api_key or not api_secret:
        raise AsrError("未配置 IFLYTEK_APP_ID / IFLYTEK_API_KEY / IFLYTEK_API_SECRET")
    return app_id, api_key, api_secret, host


def build_auth_url(host_url: str, api_key: str, api_secret: str) -> str:
    """生成带鉴权 query 的 WebSocket URL（便于单测）。"""
    parsed = urlparse(host_url)
    host = parsed.hostname or "iat-api.xfyun.cn"
    path = parsed.path or "/v2/iat"
    date = format_datetime(datetime.now(timezone.utc), usegmt=True)
    sign_origin = f"host: {host}\ndate: {date}\nGET {path} HTTP/1.1"
    signature = base64.b64encode(
        hmac.new(api_secret.encode("utf-8"), sign_origin.encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")
    authorization_origin = (
        f'api_key="{api_key}", algorithm="hmac-sha256", '
        f'headers="host date request-line", signature="{signature}"'
    )
    authorization = base64.b64encode(authorization_origin.encode("utf-8")).decode("utf-8")
    query = urlencode({"authorization": authorization, "date": date, "host": host})
    scheme = parsed.scheme or "wss"
    return f"{scheme}://{host}{path}?{query}"


def _resample_pcm16(pcm: bytes, from_rate: int, to_rate: int = 16000) -> bytes:
    if from_rate == to_rate:
        return pcm
    samples = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    if not samples:
        return b""
    ratio = from_rate / to_rate
    new_len = int(len(samples) / ratio)
    out: list[int] = []
    for index in range(new_len):
        pos = index * ratio
        left = int(pos)
        right = min(left + 1, len(samples) - 1)
        frac = pos - left
        value = int(samples[left] * (1 - frac) + samples[right] * frac)
        out.append(max(-32768, min(32767, value)))
    return struct.pack(f"<{len(out)}h", *out)


def parse_ws_message(raw: str) -> tuple[int, str]:
    """解析听写 WebSocket 返回，(data.status, 本帧文本)。"""
    payload = json.loads(raw)
    code = int(payload.get("code", -1))
    if code != 0:
        raise AsrError(payload.get("message") or f"讯飞听写失败 code={code}")
    data = payload.get("data") or {}
    result = data.get("result") or {}
    parts: list[str] = []
    for ws_item in result.get("ws") or []:
        for cw in ws_item.get("cw") or []:
            word = cw.get("w")
            if word:
                parts.append(str(word))
    return int(data.get("status", 0)), "".join(parts)


def _split_frames(pcm: bytes) -> list[bytes]:
    if not pcm:
        return []
    frames: list[bytes] = []
    offset = 0
    while offset < len(pcm):
        frames.append(pcm[offset : offset + _FRAME_BYTES])
        offset += _FRAME_BYTES
    return frames


def _frame_status(index: int, total: int) -> int:
    if total == 1:
        return 2
    if index == 0:
        return 0
    if index == total - 1:
        return 2
    return 1


async def transcribe(
    audio_bytes: bytes,
    *,
    filename: str,  # noqa: ARG001
    content_type: str,  # noqa: ARG001
) -> str:
    """整段 WAV → WebSocket 听写 → 文本。"""
    pcm, sample_rate = pcm16_mono_from_wav(audio_bytes)
    pcm = _resample_pcm16(pcm, sample_rate, 16000)
    app_id, api_key, api_secret, host = _config()
    url = build_auth_url(host, api_key, api_secret)

    try:
        import websockets
    except ImportError as exc:
        raise AsrError("缺少 websockets 依赖，请 pip install websockets") from exc

    texts: list[str] = []
    try:
        async with websockets.connect(url, max_size=8 * 1024 * 1024) as ws:
            frames = _split_frames(pcm)
            if not frames:
                await ws.send(
                    json.dumps(
                        {
                            "common": {"app_id": app_id},
                            "business": _business_params(),
                            "data": {"status": 2},
                        },
                        ensure_ascii=False,
                    )
                )
            else:
                for index, chunk in enumerate(frames):
                    message: dict[str, Any] = {
                        "data": {
                            "status": _frame_status(index, len(frames)),
                            "format": "audio/L16;rate=16000",
                            "encoding": "raw",
                            "audio": base64.b64encode(chunk).decode("ascii"),
                        }
                    }
                    if index == 0:
                        message["common"] = {"app_id": app_id}
                        message["business"] = _business_params()
                    await ws.send(json.dumps(message, ensure_ascii=False))
                    if index < len(frames) - 1:
                        await asyncio.sleep(_FRAME_INTERVAL)

            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=30.0)
                status, piece = parse_ws_message(raw)
                if piece:
                    texts.append(piece)
                if status == 2:
                    break
    except AsrError:
        raise
    except Exception as exc:
        logger.warning("iflytek iat failed: %s", exc)
        raise AsrError(f"讯飞听写失败: {exc}") from exc

    text = "".join(texts).strip()
    if not text:
        raise AsrError("未识别到有效文字")
    return text


def _business_params() -> dict[str, Any]:
    return {
        "language": os.getenv("IFLYTEK_IAT_LANGUAGE", "zh_cn"),
        "domain": os.getenv("IFLYTEK_IAT_DOMAIN", "iat"),
        "accent": os.getenv("IFLYTEK_IAT_ACCENT", "mandarin"),
        "ptt": 1,
    }
