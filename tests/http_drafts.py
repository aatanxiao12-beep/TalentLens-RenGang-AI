"""HTTP 测试：往内存解析稿塞三份画像，开场只传 id。"""

from __future__ import annotations

from src.api.data.parse_draft_repo import MemoryParseDraftRepository
from src.domain.candidate import CandidateProfile
from src.domain.job import JobProfile
from src.domain.match import MatchReport


def seed_start_ids(
    drafts: MemoryParseDraftRepository,
    candidate: CandidateProfile,
    job: JobProfile,
    match: MatchReport,
    *,
    user_id: int = 1,
) -> dict[str, str]:
    resume_id = drafts.save_resume(candidate, user_id=user_id)
    job_id = drafts.save_job(job, user_id=user_id)
    match_id = drafts.save_match(match, resume_id=resume_id, job_id=job_id, user_id=user_id)
    return {"resume_id": resume_id, "job_id": job_id, "match_id": match_id}
