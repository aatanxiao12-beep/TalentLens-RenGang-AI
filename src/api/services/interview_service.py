"""面试应用服务：编排 Agent + 仓储。不含 HTTP。"""

from __future__ import annotations

from datetime import datetime, timezone

from src.domain.candidate import CandidateProfile
from src.domain.interview import InterviewSession, InterviewStatus
from src.domain.job import JobProfile
from src.domain.match import MatchReport
from src.domain.report import InterviewReport
from src.api.data.session_repo import SessionRepository
from src.interview.agent import InterviewAgent
from src.interview.exceptions import InterviewError, InterviewReportNotFoundError
from src.summary.agent import SummaryAgent


class InterviewService:
    """开面 / 作答 / 结束 / 总结。成功才落盘。"""

    def __init__(self, agent: InterviewAgent, repo: SessionRepository) -> None:
        self._agent = agent
        self._repo = repo

    def start(
        self,
        candidate: CandidateProfile,
        job: JobProfile,
        match: MatchReport,
        *,
        user_id: int,
        max_duration_minutes: int = 40,
        wrap_up_threshold_minutes: int = 35,
    ) -> InterviewSession:
        session = self._agent.start(
            candidate,
            job,
            match,
            max_duration_minutes=max_duration_minutes,
            wrap_up_threshold_minutes=wrap_up_threshold_minutes,
        )
        self._repo.save(session, user_id=user_id)
        return session

    def get(self, session_id: str, *, user_id: int) -> InterviewSession:
        return self._repo.get(session_id, user_id=user_id)

    def list_for_user(
        self, *, user_id: int, status: InterviewStatus | None = None
    ) -> list[InterviewSession]:
        return self._repo.list_by_user(
            user_id=user_id,
            status=status.value if status is not None else None,
        )

    def submit_answer(self, session_id: str, answer: str, *, user_id: int) -> InterviewSession:
        session = self._repo.get(session_id, user_id=user_id)
        elapsed = session.elapsed_minutes_since()
        updated = self._agent.continue_(session, answer, elapsed_minutes=elapsed)
        self._repo.save(updated, user_id=user_id)
        return updated

    def end(self, session_id: str, *, user_id: int) -> InterviewSession:
        session = self._repo.get(session_id, user_id=user_id)
        if session.status == InterviewStatus.COMPLETED:
            return session
        updated = self._agent.end(session)
        self._repo.save(updated, user_id=user_id)
        return updated

    def discard(self, session_id: str, *, user_id: int) -> None:
        """放弃当场面试：删除会话，不生成总结。"""
        # get 校验归属；不存在则 404
        self._repo.get(session_id, user_id=user_id)
        self._repo.delete(session_id, user_id=user_id)

    def get_report(self, session_id: str, *, user_id: int) -> InterviewReport:
        """读取已落盘的总结，不调用模型。"""
        session = self._repo.get(session_id, user_id=user_id)
        if session.status != InterviewStatus.COMPLETED:
            raise InterviewError("面试未结束，不能查看总结")
        if session.report is None:
            raise InterviewReportNotFoundError("总结尚未生成")
        return session.report

    def report(self, session_id: str, *, user_id: int, force: bool = False) -> InterviewReport:
        """生成总结；已有则直接返回，避免重复打模型。"""
        session = self._repo.get(session_id, user_id=user_id)
        if session.status != InterviewStatus.COMPLETED:
            raise InterviewError("面试未结束，不能生成总结")
        if session.report is not None and not force:
            return session.report
        generated = SummaryAgent(self._agent.gateway).compile(session)
        session.report = generated
        session.updated_at = datetime.now(timezone.utc)
        self._repo.save(session, user_id=user_id)
        return generated
