"""语音转写 HTTP。整段上传，返回文本；面试仍走文本 answer。"""

from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from src.api.deps import get_current_user
from src.api.result import ApiResult
from src.api.schemas import AsrPublic
from src.api.users.records import UserRecord
from src.speech.asr import AsrError, transcribe_audio

router = APIRouter(tags=["asr"])

_MAX_BYTES = 10 * 1024 * 1024
_ALLOWED_SUFFIX = {".webm", ".wav", ".mp3", ".m4a", ".ogg"}
_MIME = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
}


@router.post("/api/asr", response_model=ApiResult[AsrPublic], summary="整段语音转文字")
async def transcribe(
    file: UploadFile = File(...),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[AsrPublic]:
    """录完整段后上传；前端把 text 写入回答框再 submit。"""
    _ = user
    suffix = Path(file.filename or "speech.webm").suffix.lower()
    if suffix not in _ALLOWED_SUFFIX:
        raise HTTPException(status_code=400, detail="仅支持 webm / wav / mp3 / m4a / ogg")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="音频文件为空")
    if len(raw) > _MAX_BYTES:
        raise HTTPException(status_code=400, detail="音频过长，请控制在 10 MB 以内")
    content_type = file.content_type or _MIME.get(suffix, "application/octet-stream")
    try:
        text = await transcribe_audio(
            raw,
            filename=file.filename or f"speech{suffix}",
            content_type=content_type,
        )
    except AsrError as exc:
        message = str(exc)
        if "未配置" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        raise HTTPException(status_code=502, detail=message) from exc
    return ApiResult.ok(AsrPublic(text=text))
