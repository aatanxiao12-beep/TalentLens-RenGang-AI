"""画像解析 HTTP。入参是文件或 id；解析稿由 ParseService 落库。"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from src.api.data.parse_draft_repo import ParseDraftNotFoundError
from src.api.users.records import UserRecord
from src.api.deps import get_current_user, get_parse_service
from src.api.errors import http_for_job_error, http_for_match_error, http_for_resume_error
from src.api.result import ApiResult
from src.api.schemas import (
    JobDraftListPublic,
    JobDraftPublic,
    MatchDraftPublic,
    ParseJobBody,
    ParseMatchBody,
    ResumeDraftListPublic,
    ResumeDraftPublic,
)
from src.api.services.parse_service import ParseService
from src.job.exceptions import JobProfileError, MatchReportError
from src.resume.exceptions import ResumePipelineError

_MAX_RESUME_BYTES = 8 * 1024 * 1024
_RESUME_SUFFIXES = {".pdf", ".docx"}

router = APIRouter(tags=["parse"])


@router.post("/api/resumes", response_model=ApiResult[ResumeDraftPublic], summary="解析简历")
async def parse_resume(
    file: UploadFile = File(...),
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[ResumeDraftPublic]:
    """上传 PDF/DOCX，入库并返回 resume_id 与画像。"""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _RESUME_SUFFIXES:
        raise HTTPException(status_code=400, detail="仅支持 .pdf / .docx")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="简历文件为空")
    if len(raw) > _MAX_RESUME_BYTES:
        raise HTTPException(status_code=400, detail="简历文件过大")

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = Path(tmp.name)
    try:
        resume_id, profile = await asyncio.to_thread(
            service.parse_resume, tmp_path, user_id=user.id
        )
    except ResumePipelineError as exc:
        raise http_for_resume_error(exc) from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    return ApiResult.ok(ResumeDraftPublic(resume_id=resume_id, profile=profile))


@router.get("/api/resumes", response_model=ApiResult[list[ResumeDraftListPublic]], summary="我的简历稿")
async def list_resumes(
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[list[ResumeDraftListPublic]]:
    """按创建时间倒序，默认最多 20 条。"""
    rows = await asyncio.to_thread(service.list_resumes, user_id=user.id)
    return ApiResult.ok(
        [
            ResumeDraftListPublic(
                resume_id=row.resume_id,
                label=row.label,
                current_title=row.current_title,
                target_role=row.target_role,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.get("/api/resumes/{resume_id}", response_model=ApiResult[ResumeDraftPublic], summary="读取简历稿")
async def get_resume(
    resume_id: str,
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[ResumeDraftPublic]:
    try:
        profile = await asyncio.to_thread(service.get_resume, resume_id, user_id=user.id)
    except ParseDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ApiResult.ok(ResumeDraftPublic(resume_id=resume_id, profile=profile))


@router.post("/api/jobs", response_model=ApiResult[JobDraftPublic], summary="解析岗位")
async def parse_job(
    body: ParseJobBody,
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[JobDraftPublic]:
    """岗位名称 + JD → 入库并返回 job_id。"""
    try:
        job_id, job = await asyncio.to_thread(
            service.parse_job, body.title, body.description, user_id=user.id
        )
    except JobProfileError as exc:
        raise http_for_job_error(exc) from exc
    return ApiResult.ok(JobDraftPublic(job_id=job_id, job=job))


@router.get("/api/jobs", response_model=ApiResult[list[JobDraftListPublic]], summary="我的岗位稿")
async def list_jobs(
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[list[JobDraftListPublic]]:
    rows = await asyncio.to_thread(service.list_jobs, user_id=user.id)
    return ApiResult.ok(
        [
            JobDraftListPublic(job_id=row.job_id, title=row.title, created_at=row.created_at)
            for row in rows
        ]
    )


@router.get("/api/jobs/{job_id}", response_model=ApiResult[JobDraftPublic], summary="读取岗位稿")
async def get_job(
    job_id: str,
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[JobDraftPublic]:
    try:
        job = await asyncio.to_thread(service.get_job, job_id, user_id=user.id)
    except ParseDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ApiResult.ok(JobDraftPublic(job_id=job_id, job=job))


@router.post("/api/matches", response_model=ApiResult[MatchDraftPublic], summary="人岗对照")
async def parse_match(
    body: ParseMatchBody,
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[MatchDraftPublic]:
    """用 resume_id / job_id 对照，不打分。"""
    try:
        stored = await asyncio.to_thread(
            service.parse_match, body.resume_id, body.job_id, user_id=user.id
        )
    except ParseDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MatchReportError as exc:
        raise http_for_match_error(exc) from exc
    return ApiResult.ok(
        MatchDraftPublic(
            match_id=stored.match_id,
            resume_id=stored.resume_id,
            job_id=stored.job_id,
            match=stored.report,
        )
    )


@router.get("/api/matches/{match_id}", response_model=ApiResult[MatchDraftPublic], summary="读取对照稿")
async def get_match(
    match_id: str,
    service: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[MatchDraftPublic]:
    try:
        stored = await asyncio.to_thread(service.get_match, match_id, user_id=user.id)
    except ParseDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ApiResult.ok(
        MatchDraftPublic(
            match_id=stored.match_id,
            resume_id=stored.resume_id,
            job_id=stored.job_id,
            match=stored.report,
        )
    )
