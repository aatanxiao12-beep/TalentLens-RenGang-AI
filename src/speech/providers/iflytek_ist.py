"""讯飞录音文件转写大模型：/v2/upload + /v2/getResult 轮询。"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import string
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus, urlencode

import httpx

from src.speech.asr import AsrError
from src.speech.wav import wav_duration_ms
from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("speech.iflytek_ist")

_DEFAULT_BASE = "https://office-api-ist-dx.iflyaisol.com"
_STATUS_DONE = 4
_STATUS_FAILED = -1


def _config() -> tuple[str, str, str, str]:
    load_dotenv()
    app_id = (os.getenv("IFLYTEK_APP_ID") or os.getenv("XFYUN_APP_ID") or "").strip()
    access_key_id = (os.getenv("IFLYTEK_API_KEY") or os.getenv("XFYUN_API_KEY") or "").strip()
    access_key_secret = (
        os.getenv("IFLYTEK_API_SECRET") or os.getenv("XFYUN_API_SECRET") or ""
    ).strip()
    base_url = (os.getenv("IFLYTEK_IST_BASE_URL") or _DEFAULT_BASE).strip().rstrip("/")
    if not app_id or not access_key_id or not access_key_secret:
        raise AsrError("未配置 IFLYTEK_APP_ID / IFLYTEK_API_KEY / IFLYTEK_API_SECRET")
    return app_id, access_key_id, access_key_secret, base_url


def _local_datetime() -> str:
    """东八区时间，格式 yyyy-MM-dd'T'HH:mm:ss+0800。"""
    tz = timezone(timedelta(hours=8))
    return datetime.now(tz).strftime("%Y-%m-%dT%H:%M:%S+0800")


def _signature_random(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def compute_signature(access_key_secret: str, params: dict[str, str]) -> str:
    """HMAC-SHA1 签名（与讯飞 Java TreeMap + URLEncoder 规则一致）。"""
    items = sorted(
        (key, value)
        for key, value in params.items()
        if key != "signature" and value is not None and value != ""
    )
    parts: list[str] = []
    for key, value in items:
        encoded = quote_plus(str(value), safe="", encoding="utf-8")
        parts.append(f"{key}={encoded}")
    base_string = "&".join(parts)
    digest = hmac.new(
        access_key_secret.encode("utf-8"),
        base_string.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    return base64.b64encode(digest).decode("ascii")


def _encode_query(params: dict[str, str]) -> str:
    """URL 查询串（值做标准 URL 编码）。"""
    return urlencode(params, quote_via=quote_plus)


def _text_from_lattice(lattice: object) -> str:
    """从 lattice / lattice2 列表拼接识别文本。"""
    if not isinstance(lattice, list):
        return ""
    words: list[str] = []
    for item in lattice:
        if not isinstance(item, dict):
            continue
        json_best = item.get("json_1best")
        if not json_best:
            continue
        try:
            sentence = json.loads(json_best) if isinstance(json_best, str) else json_best
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(sentence, dict):
            continue
        st = sentence.get("st") or {}
        for rt in st.get("rt") or []:
            if not isinstance(rt, dict):
                continue
            for ws in rt.get("ws") or []:
                if not isinstance(ws, dict):
                    continue
                for cw in ws.get("cw") or []:
                    if not isinstance(cw, dict):
                        continue
                    word = cw.get("w")
                    if word:
                        words.append(str(word))
    return "".join(words).strip()


def parse_order_result(order_result: str) -> str:
    """从 getResult 的 orderResult 字段提取全文；lattice 为空时回退 lattice2。"""
    if not order_result:
        return ""
    try:
        root = json.loads(order_result)
    except json.JSONDecodeError as exc:
        raise AsrError("讯飞转写结果解析失败") from exc
    if not isinstance(root, dict):
        return ""

    text = _text_from_lattice(root.get("lattice"))
    if not text:
        text = _text_from_lattice(root.get("lattice2"))
    return text


def _upload_params(
    *,
    app_id: str,
    access_key_id: str,
    filename: str,
    file_size: int,
    duration_ms: int | None,
    signature_random: str,
    date_time: str,
) -> dict[str, str]:
    params: dict[str, str] = {
        "appId": app_id,
        "accessKeyId": access_key_id,
        "dateTime": date_time,
        "signatureRandom": signature_random,
        "fileSize": str(file_size),
        "fileName": filename,
        "language": os.getenv("IFLYTEK_IST_LANGUAGE", "autodialect"),
    }
    pd = (os.getenv("IFLYTEK_IST_PD") or "").strip()
    if pd:
        params["pd"] = pd
    if (os.getenv("IFLYTEK_IST_DURATION_CHECK_DISABLE") or "").lower() in ("1", "true", "yes"):
        params["durationCheckDisable"] = "true"
    elif duration_ms is not None:
        params["duration"] = str(duration_ms)
    else:
        params["durationCheckDisable"] = "true"
    return params


async def _upload(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    access_key_secret: str,
    audio_bytes: bytes,
    filename: str,
    duration_ms: int | None,
) -> tuple[str, str]:
    app_id, access_key_id, _, _ = _config()
    signature_random = _signature_random()
    date_time = _local_datetime()
    params = _upload_params(
        app_id=app_id,
        access_key_id=access_key_id,
        filename=filename,
        file_size=len(audio_bytes),
        duration_ms=duration_ms,
        signature_random=signature_random,
        date_time=date_time,
    )
    signature = compute_signature(access_key_secret, params)
    url = f"{base_url}/v2/upload?{_encode_query(params)}"
    headers = {
        "Content-Type": "application/octet-stream",
        "signature": signature,
    }
    response = await client.post(url, headers=headers, content=audio_bytes)
    response.raise_for_status()
    payload = response.json()
    code = str(payload.get("code", ""))
    if code != "000000":
        raise AsrError(payload.get("descInfo") or f"讯飞上传失败 code={code}")
    content = payload.get("content") or {}
    order_id = content.get("orderId")
    if not order_id:
        raise AsrError("讯飞上传未返回 orderId")
    return str(order_id), signature_random


async def _poll_result(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    access_key_id: str,
    access_key_secret: str,
    order_id: str,
    signature_random: str,
) -> str:
    poll_interval = float(os.getenv("IFLYTEK_IST_POLL_INTERVAL", "1.5"))
    poll_timeout = float(os.getenv("IFLYTEK_IST_POLL_TIMEOUT", "120"))
    deadline = time.monotonic() + poll_timeout

    while time.monotonic() < deadline:
        date_time = _local_datetime()
        params = {
            "accessKeyId": access_key_id,
            "dateTime": date_time,
            "signatureRandom": signature_random,
            "orderId": order_id,
            "resultType": "transfer",
        }
        signature = compute_signature(access_key_secret, params)
        url = f"{base_url}/v2/getResult?{_encode_query(params)}"
        headers = {
            "Content-Type": "application/json",
            "signature": signature,
        }
        response = await client.post(url, headers=headers, json={})
        response.raise_for_status()
        payload = response.json()
        code = str(payload.get("code", ""))
        if code != "000000":
            raise AsrError(payload.get("descInfo") or f"讯飞查询失败 code={code}")

        content = payload.get("content") or {}
        order_info = content.get("orderInfo") or {}
        status = int(order_info.get("status", 0))
        if status == _STATUS_FAILED:
            fail_type = order_info.get("failType", "?")
            raise AsrError(f"讯飞转写失败 failType={fail_type}")
        if status == _STATUS_DONE:
            text = parse_order_result(str(content.get("orderResult") or ""))
            if not text:
                raise AsrError("未识别到有效文字")
            return text
        await asyncio.sleep(poll_interval)

    raise AsrError("讯飞转写超时，请稍后重试")


async def transcribe(
    audio_bytes: bytes,
    *,
    filename: str = "speech.wav",
    content_type: str = "audio/wav",  # noqa: ARG001
) -> str:
    """上传音频并轮询转写结果。"""
    if not audio_bytes:
        raise AsrError("音频为空")

    duration_ms: int | None = None
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix == "wav":
        try:
            duration_ms = wav_duration_ms(audio_bytes)
        except AsrError:
            duration_ms = None

    _, access_key_id, access_key_secret, base_url = _config()
    timeout = float(os.getenv("IFLYTEK_IST_TIMEOUT", "60"))
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            order_id, signature_random = await _upload(
                client,
                base_url=base_url,
                access_key_secret=access_key_secret,
                audio_bytes=audio_bytes,
                filename=filename,
                duration_ms=duration_ms,
            )
            return await _poll_result(
                client,
                base_url=base_url,
                access_key_id=access_key_id,
                access_key_secret=access_key_secret,
                order_id=order_id,
                signature_random=signature_random,
            )
    except AsrError:
        raise
    except httpx.HTTPStatusError as exc:
        body = exc.response.text[:240]
        logger.warning("iflytek ist HTTP %s: %s", exc.response.status_code, body)
        raise AsrError(f"讯飞转写失败: HTTP {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise AsrError("讯飞转写服务无响应") from exc
