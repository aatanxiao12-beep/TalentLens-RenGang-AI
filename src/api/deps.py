"""进程内依赖：Agent 单例、仓储、按场锁、当前用户。"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.api.data.session_repo import SessionRepository
from src.api.services.interview_service import InterviewService
from src.api.services.parse_service import ParseService
from src.api.settings import ApiSettings
from src.api.users.exceptions import AuthError
from src.api.users.records import UserRecord
from src.api.users.service import UserService
from src.interview.agent import InterviewAgent

_bearer = HTTPBearer(auto_error=False)


class SessionLocks:
    """同一 session_id 同时只跑一个 continue/end/report。"""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._guard = asyncio.Lock()

    @asynccontextmanager
    async def hold(self, session_id: str) -> AsyncIterator[None]:
        async with self._guard:
            lock = self._locks.setdefault(session_id, asyncio.Lock())
        await lock.acquire()
        try:
            yield
        finally:
            lock.release()


@dataclass
class ApiContext:
    """FastAPI app.state 上的运行时依赖。"""

    agent: InterviewAgent
    repo: SessionRepository
    service: InterviewService
    parse_service: ParseService
    users: UserService
    settings: ApiSettings
    locks: SessionLocks = field(default_factory=SessionLocks)


def get_context(request: Request) -> ApiContext:
    return request.app.state.ctx


def get_service(request: Request) -> InterviewService:
    return get_context(request).service


def get_locks(request: Request) -> SessionLocks:
    return get_context(request).locks


def get_settings(request: Request) -> ApiSettings:
    return get_context(request).settings


def get_parse_service(request: Request) -> ParseService:
    return get_context(request).parse_service


def get_users(request: Request) -> UserService:
    return get_context(request).users


def get_current_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if credentials is None:
        raise HTTPException(status_code=401, detail="未登录")
    return credentials.credentials


def get_current_user(
    request: Request,
    token: str = Depends(get_current_token),
) -> UserRecord:
    try:
        return get_users(request).user_from_token(token)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
