"""会话持久化接口。HTTP 生产用 MySQL；本文件仓储只给测试和对照实现。"""

from __future__ import annotations

from typing import Protocol

from src.domain.interview import InterviewSession
from src.interview.exceptions import InterviewSessionNotFoundError
from src.interview.store import SessionStore


class SessionRepository(Protocol):
    """面试会话仓储。HTTP 按 user_id 隔离；测试文件仓储用内存记归属。"""

    def save(self, session: InterviewSession, *, user_id: int) -> None:
        """覆盖写入一场会话。"""
        ...

    def get(self, session_id: str, *, user_id: int) -> InterviewSession:
        """按 id 读取。不存在或不属于该用户则 InterviewSessionNotFoundError。"""
        ...

    def exists(self, session_id: str, *, user_id: int) -> bool:
        ...

    def list_by_user(
        self, *, user_id: int, status: str | None = None
    ) -> list[InterviewSession]:
        """当前用户的场次，按 updated_at 新到旧。status 有值则只留该状态。"""
        ...

    def delete(self, session_id: str, *, user_id: int) -> None:
        """删除一场会话。不存在或不属于该用户则 InterviewSessionNotFoundError。"""
        ...


class JsonFileSessionRepository:
    """本地 JSON。HTTP 生产不要用；pytest 注入临时目录。CLI 走 src.interview.store。"""

    def __init__(self, directory=None) -> None:
        self._store = SessionStore(directory)
        self._owners: dict[str, int] = {}

    def save(self, session: InterviewSession, *, user_id: int) -> None:
        owner = self._owners.get(session.session_id)
        if owner is not None and owner != user_id:
            raise InterviewSessionNotFoundError(f"找不到面试会话: {session.session_id}")
        self._owners[session.session_id] = user_id
        self._store.save(session)

    def get(self, session_id: str, *, user_id: int) -> InterviewSession:
        if self._owners.get(session_id) != user_id:
            raise InterviewSessionNotFoundError(f"找不到面试会话: {session_id}")
        return self._store.load(session_id)

    def exists(self, session_id: str, *, user_id: int) -> bool:
        return self._owners.get(session_id) == user_id and self._store.exists(session_id)

    def list_by_user(
        self, *, user_id: int, status: str | None = None
    ) -> list[InterviewSession]:
        sessions: list[InterviewSession] = []
        for session_id, owner in self._owners.items():
            if owner != user_id or not self._store.exists(session_id):
                continue
            session = self._store.load(session_id)
            if status is not None and session.status.value != status:
                continue
            sessions.append(session)
        sessions.sort(key=lambda item: item.updated_at, reverse=True)
        return sessions

    def delete(self, session_id: str, *, user_id: int) -> None:
        if self._owners.get(session_id) != user_id or not self._store.exists(session_id):
            raise InterviewSessionNotFoundError(f"找不到面试会话: {session_id}")
        self._store.delete(session_id)
        self._owners.pop(session_id, None)
