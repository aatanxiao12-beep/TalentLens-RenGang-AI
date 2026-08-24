"""面试 HTTP 控制器。只做参数校验、锁、状态码。"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from src.api.data.parse_draft_repo import ParseDraftConflictError, ParseDraftNotFoundError
from src.api.users.records import UserRecord
from src.api.deps import (
    SessionLocks,
    get_current_user,
    get_locks,
    get_parse_service,
    get_service,
    get_settings,
)
from src.api.errors import http_for_interview_error, http_for_summary_error
from src.api.result import ApiResult
from src.api.schemas import (
    InterviewListItem,
    InterviewPublic,
    ReportPublic,
    StartInterviewBody,
    SubmitAnswerBody,
    to_list_item,
    to_public,
    to_report_public,
)
from src.domain.interview import InterviewStatus
from src.api.services.interview_service import InterviewService
from src.api.services.parse_service import ParseService
from src.api.settings import ApiSettings
from src.interview.exceptions import InterviewError
from src.summary.exceptions import SummaryError

router = APIRouter(prefix="/api/interviews", tags=["interviews"])


@router.post("", response_model=ApiResult[InterviewPublic], summary="开场面试")
async def start_interview(
    body: StartInterviewBody,
    service: InterviewService = Depends(get_service),
    settings: ApiSettings = Depends(get_settings),
    parse: ParseService = Depends(get_parse_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[InterviewPublic]:
    """用三份解析稿 id 开场并问第一题。时长未传则用 config/api.toml。"""
    try:
        candidate, job, match = await asyncio.to_thread(
            parse.load_for_interview,
            body.resume_id,
            body.job_id,
            body.match_id,
            user_id=user.id,
        )
        session = await asyncio.to_thread(
            service.start,
            candidate,
            job,
            match,
            user_id=user.id,
            max_duration_minutes=body.max_duration_minutes or settings.max_duration_minutes,
            wrap_up_threshold_minutes=body.wrap_up_threshold_minutes
            or settings.wrap_up_threshold_minutes,
        )
    except ParseDraftNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ParseDraftConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except InterviewError as exc:
        raise http_for_interview_error(exc) from exc
    return ApiResult.ok(to_public(session))


@router.get("", response_model=ApiResult[list[InterviewListItem]], summary="我的场次")
async def list_interviews(
    status: InterviewStatus | None = None,
    service: InterviewService = Depends(get_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[list[InterviewListItem]]:
    """当前用户的场次摘要。可按 status 过滤：in_progress / completed 等。"""
    try:
        sessions = await asyncio.to_thread(
            service.list_for_user, user_id=user.id, status=status
        )
    except InterviewError as exc:
        raise http_for_interview_error(exc) from exc
    return ApiResult.ok([to_list_item(item) for item in sessions])


@router.get("/{session_id}", response_model=ApiResult[InterviewPublic], summary="读取当前题")
async def get_interview(
    session_id: str,
    service: InterviewService = Depends(get_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[InterviewPublic]:
    """取当场状态：当前题、焦点、最近评测。不含完整会话。"""
    try:
        session = await asyncio.to_thread(service.get, session_id, user_id=user.id)
    except InterviewError as exc:
        raise http_for_interview_error(exc) from exc
    return ApiResult.ok(to_public(session))


@router.post(
    "/{session_id}/answers",
    response_model=ApiResult[InterviewPublic],
    summary="提交作答",
)
async def submit_answer(
    session_id: str,
    body: SubmitAnswerBody,
    service: InterviewService = Depends(get_service),
    locks: SessionLocks = Depends(get_locks),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[InterviewPublic]:
    """评测本轮并出下一题。超长回答拒绝且不落盘。"""
    async with locks.hold(session_id):
        try:
            session = await asyncio.to_thread(
                service.submit_answer, session_id, body.answer, user_id=user.id
            )
        except InterviewError as exc:
            raise http_for_interview_error(exc) from exc
    return ApiResult.ok(to_public(session))


@router.post("/{session_id}/end", response_model=ApiResult[InterviewPublic], summary="结束面试")
async def end_interview(
    session_id: str,
    service: InterviewService = Depends(get_service),
    locks: SessionLocks = Depends(get_locks),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[InterviewPublic]:
    """人工收场。结束后才能生成总结。"""
    async with locks.hold(session_id):
        try:
            session = await asyncio.to_thread(service.end, session_id, user_id=user.id)
        except InterviewError as exc:
            raise http_for_interview_error(exc) from exc
    return ApiResult.ok(to_public(session))


@router.delete(
    "/{session_id}",
    response_model=ApiResult[None],
    summary="放弃面试",
)
async def discard_interview(
    session_id: str,
    service: InterviewService = Depends(get_service),
    locks: SessionLocks = Depends(get_locks),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[None]:
    """删除当场会话，不生成总结；列表里也不再出现。"""
    async with locks.hold(session_id):
        try:
            await asyncio.to_thread(service.discard, session_id, user_id=user.id)
        except InterviewError as exc:
            raise http_for_interview_error(exc) from exc
    return ApiResult.ok(None)


@router.get("/{session_id}/report", response_model=ApiResult[ReportPublic], summary="读取总结")
async def get_interview_report(
    session_id: str,
    service: InterviewService = Depends(get_service),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[ReportPublic]:
    """返回已生成的总结，不重复调用模型。"""
    try:
        report = await asyncio.to_thread(service.get_report, session_id, user_id=user.id)
    except InterviewError as exc:
        raise http_for_interview_error(exc) from exc
    return ApiResult.ok(to_report_public(report))


@router.post("/{session_id}/report", response_model=ApiResult[ReportPublic], summary="生成总结")
async def interview_report(
    session_id: str,
    force: bool = False,
    service: InterviewService = Depends(get_service),
    locks: SessionLocks = Depends(get_locks),
    user: UserRecord = Depends(get_current_user),
) -> ApiResult[ReportPublic]:
    """须已结束。首次生成后写入会话；再次调用直接返回缓存。force=true 时重新生成。"""
    async with locks.hold(session_id):
        try:
            report = await asyncio.to_thread(
                service.report, session_id, user_id=user.id, force=force
            )
        except InterviewError as exc:
            raise http_for_interview_error(exc) from exc
        except SummaryError as exc:
            raise http_for_summary_error(exc) from exc
    return ApiResult.ok(to_report_public(report))
