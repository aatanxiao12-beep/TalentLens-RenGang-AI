"""面试 Agent 对外接口：start / continue / end。底层走 LangGraph。"""

from __future__ import annotations

from typing import Optional

from src.domain.candidate import CandidateProfile
from src.domain.interview import InterviewSession, InterviewStatus, _utc_now, create_interview_session
from src.domain.job import JobProfile
from src.domain.match import MatchReport
from src.interview.context import guard_incoming_answer
from src.interview.exceptions import InterviewError, InterviewNotAwaitingError
from src.interview.graph import build_interview_graph
from src.llm.gateway import LLMGateway, LLMGatewayError, create_gateway


class InterviewAgent:
    """一场面试一个 Agent 实例，复用 compiled graph。"""

    def __init__(self, gateway: LLMGateway) -> None:
        self.gateway = gateway
        self.graph = build_interview_graph(gateway)

    def start(
        self,
        candidate: CandidateProfile,
        job: JobProfile,
        match: MatchReport,
        *,
        max_duration_minutes: int = 40,
        wrap_up_threshold_minutes: int = 35,
    ) -> InterviewSession:
        session = create_interview_session(
            candidate,
            job,
            match,
            max_duration_minutes=max_duration_minutes,
            wrap_up_threshold_minutes=wrap_up_threshold_minutes,
        )
        out = self.graph.invoke({"session_data": session.model_dump(mode="json"), "incoming_answer": ""})
        return InterviewSession.model_validate(out["session_data"])

    def continue_(self, session: InterviewSession, answer: str, *, elapsed_minutes: Optional[int] = None) -> InterviewSession:
        if session.status == InterviewStatus.COMPLETED:
            raise InterviewError("面试已结束")
        if not session.awaiting_answer():
            raise InterviewNotAwaitingError("当前没有待回答的问题")
        text = guard_incoming_answer(answer)
        if elapsed_minutes is not None:
            session.elapsed_minutes = max(0, elapsed_minutes)
            session.updated_at = _utc_now()
        out = self.graph.invoke(
            {
                "session_data": session.model_dump(mode="json"),
                "incoming_answer": text,
            }
        )
        return InterviewSession.model_validate(out["session_data"])

    def end(self, session: InterviewSession) -> InterviewSession:
        session.status = InterviewStatus.COMPLETED
        session.completed_at = _utc_now()
        session.elapsed_minutes = session.elapsed_minutes_since(session.completed_at)
        session.updated_at = session.completed_at
        return session


def _agent(gateway: Optional[LLMGateway]) -> InterviewAgent:
    try:
        llm = gateway if gateway is not None else create_gateway(temperature=0, max_tokens=2048)
    except LLMGatewayError as exc:
        raise InterviewError(f"未配置 LLM，无法开始面试: {exc}") from exc
    return InterviewAgent(llm)


def start_interview(
    candidate: CandidateProfile,
    job: JobProfile,
    match: MatchReport,
    *,
    gateway: Optional[LLMGateway] = None,
    max_duration_minutes: int = 40,
    wrap_up_threshold_minutes: int = 35,
) -> InterviewSession:
    """开场：冻住画像并问第一题。"""
    return _agent(gateway).start(
        candidate,
        job,
        match,
        max_duration_minutes=max_duration_minutes,
        wrap_up_threshold_minutes=wrap_up_threshold_minutes,
    )


def continue_interview(
    session: InterviewSession,
    answer: str,
    *,
    gateway: Optional[LLMGateway] = None,
    elapsed_minutes: Optional[int] = None,
) -> InterviewSession:
    """记回答、评分；校验 next_route 后再套硬规则，然后出题或结束。"""
    return _agent(gateway).continue_(session, answer, elapsed_minutes=elapsed_minutes)


def end_interview(session: InterviewSession) -> InterviewSession:
    """人工结束。不调用 LLM。"""
    session.status = InterviewStatus.COMPLETED
    session.completed_at = _utc_now()
    session.elapsed_minutes = session.elapsed_minutes_since(session.completed_at)
    session.updated_at = session.completed_at
    return session
