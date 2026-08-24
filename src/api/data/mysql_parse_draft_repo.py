"""解析稿 MySQL 仓储。整包 JSON，对照稿记下简历/岗位 id，按 user_id 隔离。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from src.api.data.http_schema import ensure_http_schema
from src.api.data.parse_draft_repo import (
    ParseDraftNotFoundError,
    StoredMatch,
    JobDraftListItem,
    ResumeDraftListItem,
    _job_list_item,
    _resume_list_item,
    utc_now,
)
from src.domain.candidate import CandidateProfile
from src.domain.interview import new_session_id
from src.domain.job import JobProfile
from src.domain.match import MatchReport
from src.interview.exceptions import InterviewError
from src.utils.logger import get_logger

logger = get_logger("api.mysql.drafts")


class MysqlParseDraftRepository:
    """HTTP 解析稿。满足 ParseDraftRepository。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        ensure_http_schema(engine)

    def save_resume(self, profile: CandidateProfile, *, user_id: int) -> str:
        return self._insert("resume_drafts", profile.model_dump(mode="json"), user_id)

    def get_resume(self, resume_id: str, *, user_id: int) -> CandidateProfile:
        data = self._load("resume_drafts", resume_id, "简历解析稿", user_id)
        return CandidateProfile.model_validate(data)

    def save_job(self, job: JobProfile, *, user_id: int) -> str:
        return self._insert("job_drafts", job.model_dump(mode="json"), user_id)

    def get_job(self, job_id: str, *, user_id: int) -> JobProfile:
        data = self._load("job_drafts", job_id, "岗位解析稿", user_id)
        return JobProfile.model_validate(data)

    def save_match(
        self, report: MatchReport, *, resume_id: str, job_id: str, user_id: int
    ) -> str:
        draft_id = new_session_id()
        payload = json.dumps(report.model_dump(mode="json"), ensure_ascii=False)
        try:
            with self._engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO match_drafts
                          (draft_id, user_id, resume_id, job_id, payload, created_at)
                        VALUES
                          (:draft_id, :user_id, :resume_id, :job_id, :payload, :created_at)
                        """
                    ),
                    {
                        "draft_id": draft_id,
                        "user_id": user_id,
                        "resume_id": resume_id,
                        "job_id": job_id,
                        "payload": payload,
                        "created_at": utc_now(),
                    },
                )
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法写入解析稿: {exc}") from exc
        logger.info("match draft saved id=%s user_id=%s", draft_id, user_id)
        return draft_id

    def get_match(self, match_id: str, *, user_id: int) -> StoredMatch:
        try:
            with self._engine.connect() as conn:
                row = conn.execute(
                    text(
                        """
                        SELECT resume_id, job_id, payload
                        FROM match_drafts
                        WHERE draft_id = :id AND user_id = :user_id
                        """
                    ),
                    {"id": match_id, "user_id": user_id},
                ).fetchone()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取解析稿: {exc}") from exc
        if row is None:
            raise ParseDraftNotFoundError(f"找不到对照解析稿: {match_id}")
        data = _as_dict(row[2], match_id)
        return StoredMatch(
            match_id=match_id,
            resume_id=str(row[0]),
            job_id=str(row[1]),
            report=MatchReport.model_validate(data),
        )

    def list_resumes(self, *, user_id: int, limit: int = 20) -> list[ResumeDraftListItem]:
        return self._list_resume_items(user_id=user_id, limit=limit)

    def list_jobs(self, *, user_id: int, limit: int = 20) -> list[JobDraftListItem]:
        return self._list_job_items(user_id=user_id, limit=limit)

    def _list_resume_items(self, *, user_id: int, limit: int) -> list[ResumeDraftListItem]:
        try:
            with self._engine.connect() as conn:
                rows = conn.execute(
                    text(
                        """
                        SELECT draft_id, payload, created_at
                        FROM resume_drafts
                        WHERE user_id = :user_id
                        ORDER BY created_at DESC
                        LIMIT :limit
                        """
                    ),
                    {"user_id": user_id, "limit": limit},
                ).fetchall()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取解析稿列表: {exc}") from exc
        items: list[ResumeDraftListItem] = []
        for row in rows:
            data = _as_dict(row[1], str(row[0]))
            profile = CandidateProfile.model_validate(data)
            created_at = row[2] if isinstance(row[2], datetime) else utc_now()
            items.append(_resume_list_item(str(row[0]), profile, created_at))
        return items

    def _list_job_items(self, *, user_id: int, limit: int) -> list[JobDraftListItem]:
        try:
            with self._engine.connect() as conn:
                rows = conn.execute(
                    text(
                        """
                        SELECT draft_id, payload, created_at
                        FROM job_drafts
                        WHERE user_id = :user_id
                        ORDER BY created_at DESC
                        LIMIT :limit
                        """
                    ),
                    {"user_id": user_id, "limit": limit},
                ).fetchall()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取解析稿列表: {exc}") from exc
        items: list[JobDraftListItem] = []
        for row in rows:
            data = _as_dict(row[1], str(row[0]))
            job = JobProfile.model_validate(data)
            created_at = row[2] if isinstance(row[2], datetime) else utc_now()
            items.append(_job_list_item(str(row[0]), job, created_at))
        return items

    def _insert(self, table: str, payload: dict, user_id: int) -> str:
        if table not in {"resume_drafts", "job_drafts"}:
            raise ValueError(f"非法解析稿表: {table}")
        draft_id = new_session_id()
        raw = json.dumps(payload, ensure_ascii=False)
        try:
            with self._engine.begin() as conn:
                conn.execute(
                    text(
                        f"""
                        INSERT INTO {table}
                          (draft_id, user_id, payload, created_at)
                        VALUES
                          (:draft_id, :user_id, :payload, :created_at)
                        """
                    ),
                    {
                        "draft_id": draft_id,
                        "user_id": user_id,
                        "payload": raw,
                        "created_at": utc_now(),
                    },
                )
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法写入解析稿: {exc}") from exc
        logger.info("parse draft saved table=%s id=%s user_id=%s", table, draft_id, user_id)
        return draft_id

    def _load(self, table: str, draft_id: str, label: str, user_id: int) -> dict[str, Any]:
        if table not in {"resume_drafts", "job_drafts"}:
            raise ValueError(f"非法解析稿表: {table}")
        try:
            with self._engine.connect() as conn:
                row = conn.execute(
                    text(
                        f"""
                        SELECT payload FROM {table}
                        WHERE draft_id = :id AND user_id = :user_id
                        """
                    ),
                    {"id": draft_id, "user_id": user_id},
                ).fetchone()
        except SQLAlchemyError as exc:
            raise InterviewError(f"无法读取解析稿: {exc}") from exc
        if row is None:
            raise ParseDraftNotFoundError(f"找不到{label}: {draft_id}")
        return _as_dict(row[0], draft_id)


def _as_dict(raw: Any, draft_id: str) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise InterviewError(f"解析稿损坏: {draft_id}") from exc
    elif isinstance(raw, dict):
        data = raw
    else:
        raise InterviewError(f"解析稿损坏: {draft_id}")
    if not isinstance(data, dict):
        raise InterviewError(f"解析稿损坏: {draft_id}")
    return data
