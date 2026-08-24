"""画像解析应用服务：解析并写入解析稿，后续只认 id。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.api.data.parse_draft_repo import (
    JobDraftListItem,
    ParseDraftConflictError,
    ParseDraftRepository,
    ResumeDraftListItem,
    StoredMatch,
)
from src.domain.candidate import CandidateProfile
from src.domain.job import JobProfile
from src.domain.match import MatchReport
from src.job import parse_job, parse_match
from src.resume.filler import SemanticFiller
from src.resume.pipeline import ResumePipeline


class ParseService:
    """简历 / 岗位 / 对照。Gateway 与解析稿仓储由组装处注入。"""

    def __init__(self, gateway: Any, drafts: ParseDraftRepository) -> None:
        self._gateway = gateway
        self._drafts = drafts

    def parse_resume(self, path: Path, *, user_id: int) -> tuple[str, CandidateProfile]:
        filler = SemanticFiller(self._gateway)
        profile = ResumePipeline(filler=filler).process(path, fill=True).profile
        return self._drafts.save_resume(profile, user_id=user_id), profile

    def parse_job(self, title: str, description: str, *, user_id: int) -> tuple[str, JobProfile]:
        job = parse_job(title, description, gateway=self._gateway)
        return self._drafts.save_job(job, user_id=user_id), job

    def parse_match(self, resume_id: str, job_id: str, *, user_id: int) -> StoredMatch:
        candidate = self._drafts.get_resume(resume_id, user_id=user_id)
        job = self._drafts.get_job(job_id, user_id=user_id)
        report = parse_match(candidate, job, gateway=self._gateway)
        match_id = self._drafts.save_match(
            report, resume_id=resume_id, job_id=job_id, user_id=user_id
        )
        return StoredMatch(
            match_id=match_id, resume_id=resume_id, job_id=job_id, report=report
        )

    def get_resume(self, resume_id: str, *, user_id: int) -> CandidateProfile:
        return self._drafts.get_resume(resume_id, user_id=user_id)

    def get_job(self, job_id: str, *, user_id: int) -> JobProfile:
        return self._drafts.get_job(job_id, user_id=user_id)

    def get_match(self, match_id: str, *, user_id: int) -> StoredMatch:
        return self._drafts.get_match(match_id, user_id=user_id)

    def list_resumes(self, *, user_id: int, limit: int = 20) -> list[ResumeDraftListItem]:
        return self._drafts.list_resumes(user_id=user_id, limit=limit)

    def list_jobs(self, *, user_id: int, limit: int = 20) -> list[JobDraftListItem]:
        return self._drafts.list_jobs(user_id=user_id, limit=limit)

    def load_for_interview(
        self, resume_id: str, job_id: str, match_id: str, *, user_id: int
    ) -> tuple[CandidateProfile, JobProfile, MatchReport]:
        """开场：用 id 取三份稿；对照必须来自这一对简历/岗位。"""
        candidate = self._drafts.get_resume(resume_id, user_id=user_id)
        job = self._drafts.get_job(job_id, user_id=user_id)
        stored = self._drafts.get_match(match_id, user_id=user_id)
        if stored.resume_id != resume_id or stored.job_id != job_id:
            raise ParseDraftConflictError("对照结果与所选简历/岗位不一致")
        return candidate, job, stored.report
