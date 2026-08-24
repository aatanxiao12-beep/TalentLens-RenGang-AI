"""领域异常 → HTTP 状态码；对外仍是 ApiResult 形状。"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.api.users.exceptions import AuthError, UserConflictError, UserStoreError
from src.job.exceptions import EmptyJobInputError, JobProfileError, MatchReportError
from src.resume.exceptions import EmptyDocumentError, ResumePipelineError, UnsupportedDocumentError
from src.interview.exceptions import (
    InterviewAnswerTooLongError,
    InterviewError,
    InterviewNotAwaitingError,
    InterviewReportNotFoundError,
    InterviewSessionNotFoundError,
)
from src.summary.exceptions import SummaryError


def http_for_interview_error(exc: InterviewError) -> HTTPException:
    if isinstance(exc, InterviewSessionNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, InterviewReportNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, InterviewNotAwaitingError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, InterviewAnswerTooLongError):
        return HTTPException(status_code=400, detail=str(exc))
    text = str(exc)
    if "已结束" in text or "未结束" in text:
        return HTTPException(status_code=409, detail=text)
    if "非法 session_id" in text:
        return HTTPException(status_code=400, detail=text)
    if "损坏" in text or "无法还原" in text:
        return HTTPException(status_code=500, detail=text)
    if "MySQL" in text or "无法写入面试会话" in text or "无法读取面试会话" in text:
        return HTTPException(status_code=503, detail=text)
    if "无法写入解析稿" in text or "无法读取解析稿" in text or "解析稿损坏" in text:
        return HTTPException(status_code=503, detail=text)
    if "无法写入用户" in text or "无法读取用户" in text or "无法初始化 MySQL" in text:
        return HTTPException(status_code=503, detail=text)
    if "模型" in text or "LLM" in text:
        return HTTPException(status_code=502, detail=text)
    return HTTPException(status_code=400, detail=text)


def http_for_summary_error(exc: SummaryError) -> HTTPException:
    return HTTPException(status_code=502, detail=str(exc))


def http_for_resume_error(exc: ResumePipelineError) -> HTTPException:
    if isinstance(exc, (UnsupportedDocumentError, EmptyDocumentError)):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def http_for_job_error(exc: JobProfileError) -> HTTPException:
    if isinstance(exc, EmptyJobInputError):
        return HTTPException(status_code=400, detail=str(exc))
    text = str(exc)
    if "LLM" in text or "编译失败" in text:
        return HTTPException(status_code=502, detail=text)
    return HTTPException(status_code=400, detail=text)


def http_for_match_error(exc: MatchReportError) -> HTTPException:
    text = str(exc)
    if "必须是" in text:
        return HTTPException(status_code=400, detail=text)
    return HTTPException(status_code=502, detail=text)


def register_exception_handlers(app: FastAPI) -> None:
    """把 FastAPI 默认的 detail 改成 {code, message, data}。"""

    @app.exception_handler(HTTPException)
    async def _http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        return _fail(exc.status_code, _as_message(exc.detail))

    @app.exception_handler(UserConflictError)
    async def _user_conflict(_request: Request, exc: UserConflictError) -> JSONResponse:
        return _fail(409, str(exc))

    @app.exception_handler(AuthError)
    async def _auth_error(_request: Request, exc: AuthError) -> JSONResponse:
        return _fail(401, str(exc))

    @app.exception_handler(UserStoreError)
    async def _user_store(_request: Request, exc: UserStoreError) -> JSONResponse:
        return _fail(503, str(exc))

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return _fail(422, _as_message(exc.errors()))


def _fail(code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content={"code": code, "message": message, "data": None},
    )


def _as_message(detail: object) -> str:
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list) and detail:
        first = detail[0]
        if isinstance(first, dict):
            return str(first.get("msg") or "参数不合法")
        return str(first)
    return str(detail)
