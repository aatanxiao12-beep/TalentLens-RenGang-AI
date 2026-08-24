"""解析稿仓储：简历 / 岗位 / 对照。HTTP 用；CLI 不走这里。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from src.domain.candidate import CandidateProfile
from src.domain.interview import new_session_id
from src.domain.job import JobProfile
from src.domain.match import MatchReport


class ParseDraftNotFoundError(Exception):
    """解析稿 id 不存在，或不属于当前用户。"""


class ParseDraftConflictError(Exception):
    """对照稿与所选简历/岗位不是同一对。"""


@dataclass(frozen=True)
class ResumeDraftListItem:
    """简历稿列表一行摘要。"""

    resume_id: str
    label: str
    current_title: str | None
    target_role: str | None
    created_at: datetime


@dataclass(frozen=True)
class JobDraftListItem:
    """岗位稿列表一行摘要。"""

    job_id: str
    title: str
    created_at: datetime


@dataclass(frozen=True)
class StoredMatch:
    match_id: str
    resume_id: str
    job_id: str
    report: MatchReport


class ParseDraftRepository(Protocol):
    def save_resume(self, profile: CandidateProfile, *, user_id: int) -> str: ...

    def get_resume(self, resume_id: str, *, user_id: int) -> CandidateProfile: ...

    def save_job(self, job: JobProfile, *, user_id: int) -> str: ...

    def get_job(self, job_id: str, *, user_id: int) -> JobProfile: ...

    def save_match(
        self, report: MatchReport, *, resume_id: str, job_id: str, user_id: int
    ) -> str: ...

    def get_match(self, match_id: str, *, user_id: int) -> StoredMatch: ...

    def list_resumes(self, *, user_id: int, limit: int = 20) -> list[ResumeDraftListItem]: ...

    def list_jobs(self, *, user_id: int, limit: int = 20) -> list[JobDraftListItem]: ...


@dataclass
class _OwnedResume:
    user_id: int
    profile: CandidateProfile
    created_at: datetime


@dataclass
class _OwnedJob:
    user_id: int
    job: JobProfile
    created_at: datetime


@dataclass
class _OwnedMatch:
    user_id: int
    stored: StoredMatch


class MemoryParseDraftRepository:
    """进程内字典。pytest 注入，不碰 MySQL。按 user_id 隔离。"""

    def __init__(self) -> None:
        self.resumes: dict[str, _OwnedResume] = {}
        self.jobs: dict[str, _OwnedJob] = {}
        self.matches: dict[str, _OwnedMatch] = {}

    def save_resume(self, profile: CandidateProfile, *, user_id: int) -> str:
        draft_id = new_session_id()
        self.resumes[draft_id] = _OwnedResume(
            user_id=user_id, profile=profile, created_at=utc_now()
        )
        return draft_id

    def get_resume(self, resume_id: str, *, user_id: int) -> CandidateProfile:
        row = self.resumes.get(resume_id)
        if row is None or row.user_id != user_id:
            raise ParseDraftNotFoundError(f"找不到简历解析稿: {resume_id}")
        return row.profile

    def save_job(self, job: JobProfile, *, user_id: int) -> str:
        draft_id = new_session_id()
        self.jobs[draft_id] = _OwnedJob(user_id=user_id, job=job, created_at=utc_now())
        return draft_id

    def get_job(self, job_id: str, *, user_id: int) -> JobProfile:
        row = self.jobs.get(job_id)
        if row is None or row.user_id != user_id:
            raise ParseDraftNotFoundError(f"找不到岗位解析稿: {job_id}")
        return row.job

    def save_match(
        self, report: MatchReport, *, resume_id: str, job_id: str, user_id: int
    ) -> str:
        draft_id = new_session_id()
        self.matches[draft_id] = _OwnedMatch(
            user_id=user_id,
            stored=StoredMatch(
                match_id=draft_id, resume_id=resume_id, job_id=job_id, report=report
            ),
        )
        return draft_id

    def get_match(self, match_id: str, *, user_id: int) -> StoredMatch:
        row = self.matches.get(match_id)
        if row is None or row.user_id != user_id:
            raise ParseDraftNotFoundError(f"找不到对照解析稿: {match_id}")
        return row.stored

    def list_resumes(self, *, user_id: int, limit: int = 20) -> list[ResumeDraftListItem]:
        rows = [
            (draft_id, row)
            for draft_id, row in self.resumes.items()
            if row.user_id == user_id
        ]
        rows.sort(key=lambda item: item[1].created_at, reverse=True)
        return [_resume_list_item(draft_id, row.profile, row.created_at) for draft_id, row in rows[:limit]]

    def list_jobs(self, *, user_id: int, limit: int = 20) -> list[JobDraftListItem]:
        rows = [(draft_id, row) for draft_id, row in self.jobs.items() if row.user_id == user_id]
        rows.sort(key=lambda item: item[1].created_at, reverse=True)
        return [_job_list_item(draft_id, row.job, row.created_at) for draft_id, row in rows[:limit]]


def _resume_label(profile: CandidateProfile) -> str:
    info = profile.basic_info
    if info.name and info.name.strip():
        return info.name.strip()
    if info.current_title and info.current_title.strip():
        return info.current_title.strip()
    return "未命名简历"


def _resume_list_item(
    resume_id: str, profile: CandidateProfile, created_at: datetime
) -> ResumeDraftListItem:
    info = profile.basic_info
    return ResumeDraftListItem(
        resume_id=resume_id,
        label=_resume_label(profile),
        current_title=info.current_title,
        target_role=info.target_role,
        created_at=created_at,
    )


def _job_list_item(job_id: str, job: JobProfile, created_at: datetime) -> JobDraftListItem:
    return JobDraftListItem(
        job_id=job_id,
        title=job.title,
        created_at=created_at,
    )


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
