"""HTTP 面试会话仓储：整份 InterviewSession 以 JSON 写入 MySQL。

CLI 不走这里。测试可继续注入 JsonFileSessionRepository。
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from src.api.data.http_engine import http_engine_from_settings, http_store_kind
from src.api.data.http_schema import ensure_http_schema
from src.domain.interview import InterviewSession
from src.interview.exceptions import InterviewError, InterviewSessionNotFoundError
from src.utils.logger import get_logger

logger = get_logger("api.mysql")


class MysqlSessionRepository:
    """按 session_id + user_id 覆盖写入 / 读取。满足 SessionRepository。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        ensure_http_schema(engine)

    @classmethod
    def from_settings(cls, settings: Any) -> MysqlSessionRepository:
        return cls(http_engine_from_settings(settings))

    def save(self, session: InterviewSession, *, user_id: int) -> None:
        payload = json.dumps(session.model_dump(mode="json"), ensure_ascii=False)
        try:
            with self._engine.begin() as conn:
                row = conn.execute(
                    text(
                        "SELECT user_id FROM interview_sessions WHERE session_id = :id"
                    ),
                    {"id": session.session_id},
                ).fetchone()
                if row is None:
                    conn.execute(
                        text(
                            """
                            INSERT INTO interview_sessions
                              (session_id, user_id, status, payload, created_at, updated_at)
                            VALUES
                              (:session_id, :user_id, :status, :payload, :created_at, :updated_at)
                            """
                        ),
                        {
                            "session_id": session.session_id,
                            "user_id": user_id,
                            "status": session.status.value,
                            "payload": payload,
                            "created_at": session.created_at,
                            "updated_at": session.updated_at,
                        },
                    )
                elif int(row[0]) != user_id:
                    raise InterviewSessionNotFoundError(
                        f"找不到面试会话: {session.session_id}"
                    )
                else:
                    conn.execute(
                        text(
                            """
                            UPDATE interview_sessions
                            SET status = :status,
                                payload = :payload,
                                updated_at = :updated_at
                            WHERE session_id = :session_id AND user_id = :user_id
                            """
                        ),
                        {
                            "session_id": session.session_id,
                            "user_id": user_id,
                            "status": session.status.value,
                            "payload": payload,
                            "updated_at": session.updated_at,
                        },
                    )
        except InterviewSessionNotFoundError:
            raise
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法写入面试会话: {exc}") from exc
        store = http_store_kind(self._engine)
        logger.info("session saved id=%s user_id=%s store=%s", session.session_id, user_id, store)

    def get(self, session_id: str, *, user_id: int) -> InterviewSession:
        try:
            with self._engine.connect() as conn:
                row = conn.execute(
                    text(
                        """
                        SELECT payload FROM interview_sessions
                        WHERE session_id = :id AND user_id = :user_id
                        """
                    ),
                    {"id": session_id, "user_id": user_id},
                ).fetchone()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取面试会话: {exc}") from exc
        if row is None:
            raise InterviewSessionNotFoundError(f"找不到面试会话: {session_id}")
        return _payload_to_session(session_id, row[0])

    def exists(self, session_id: str, *, user_id: int) -> bool:
        try:
            with self._engine.connect() as conn:
                row = conn.execute(
                    text(
                        """
                        SELECT 1 FROM interview_sessions
                        WHERE session_id = :id AND user_id = :user_id
                        """
                    ),
                    {"id": session_id, "user_id": user_id},
                ).fetchone()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取面试会话: {exc}") from exc
        return row is not None

    def list_by_user(
        self, *, user_id: int, status: str | None = None
    ) -> list[InterviewSession]:
        sql = """
            SELECT session_id, payload FROM interview_sessions
            WHERE user_id = :user_id
        """
        params: dict[str, Any] = {"user_id": user_id}
        if status is not None:
            sql += " AND status = :status"
            params["status"] = status
        sql += " ORDER BY updated_at DESC"
        try:
            with self._engine.connect() as conn:
                rows = conn.execute(text(sql), params).fetchall()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取面试会话: {exc}") from exc
        return [_payload_to_session(str(row[0]), row[1]) for row in rows]

    def delete(self, session_id: str, *, user_id: int) -> None:
        try:
            with self._engine.begin() as conn:
                result = conn.execute(
                    text(
                        """
                        DELETE FROM interview_sessions
                        WHERE session_id = :id AND user_id = :user_id
                        """
                    ),
                    {"id": session_id, "user_id": user_id},
                )
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法删除面试会话: {exc}") from exc
        if result.rowcount == 0:
            raise InterviewSessionNotFoundError(f"找不到面试会话: {session_id}")
        store = http_store_kind(self._engine)
        logger.info("session deleted id=%s user_id=%s store=%s", session_id, user_id, store)


def _payload_to_session(session_id: str, raw: Any) -> InterviewSession:
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise InterviewError(f"面试会话损坏: {session_id}") from exc
    elif isinstance(raw, dict):
        data = raw
    else:
        raise InterviewError(f"面试会话损坏: {session_id}")
    try:
        return InterviewSession.model_validate(data)
    except Exception as exc:
        raise InterviewError(f"面试会话无法还原: {session_id}") from exc
