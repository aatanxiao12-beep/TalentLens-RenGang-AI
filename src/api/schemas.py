"""HTTP 对外形状。不把整份 InterviewSession 暴露给客户端。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.api.users.schemas import (
    LoginBody,
    RegisterBody,
    TokenPublic,
    UserPublic,
)

from src.domain.candidate import CandidateProfile
from src.domain.grade import GRADE_LABELS, MATCH_GRADE_LABELS
from src.domain.interview import HistoryKind, InterviewHistoryItem, InterviewSession
from src.domain.job import JobProfile
from src.domain.match import MatchReport
from src.domain.report import InterviewReport
from src.interview.router import completed_qa_rounds

# 回顾侧栏里单答展示上限，完整原文仍在会话 JSON。
_MAX_TURN_ANSWER_CHARS = 400


class ParseJobBody(BaseModel):
    """岗位画像：名称 + JD 正文。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)


class ParseMatchBody(BaseModel):
    """人岗对照：只传已入库的解析稿 id。"""

    model_config = ConfigDict(extra="forbid")

    resume_id: str = Field(..., min_length=1)
    job_id: str = Field(..., min_length=1)


class StartInterviewBody(BaseModel):
    """开场：三份解析稿 id；时长不传则用 config/api.toml。"""

    model_config = ConfigDict(extra="forbid")

    resume_id: str = Field(..., min_length=1)
    job_id: str = Field(..., min_length=1)
    match_id: str = Field(..., min_length=1)
    max_duration_minutes: Optional[int] = Field(default=None, ge=1, le=180)
    wrap_up_threshold_minutes: Optional[int] = Field(default=None, ge=1, le=180)


class ResumeDraftPublic(BaseModel):
    resume_id: str
    profile: CandidateProfile


class ResumeDraftListPublic(BaseModel):
    """简历稿列表一行。"""

    resume_id: str
    label: str
    current_title: Optional[str] = None
    target_role: Optional[str] = None
    created_at: datetime


class JobDraftPublic(BaseModel):
    job_id: str
    job: JobProfile


class JobDraftListPublic(BaseModel):
    """岗位稿列表一行。"""

    job_id: str
    title: str
    created_at: datetime


class MatchDraftPublic(BaseModel):
    match_id: str
    resume_id: str
    job_id: str
    match: MatchReport


class SubmitAnswerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(..., min_length=1)


class InterviewListItem(BaseModel):
    """场次列表一行。不含问答原文、画像、总结。"""

    session_id: str
    status: str
    job_title: str
    candidate_name: Optional[str] = None
    current_focus_name: Optional[str] = None
    question_count: int
    completed_rounds: int
    elapsed_minutes: int
    created_at: datetime
    updated_at: datetime


class InterviewTurnPublic(BaseModel):
    """已完成的一轮问答，供当场回顾。"""

    round: int
    question: str
    focus_name: Optional[str] = None
    answer: Optional[str] = None
    grade: Optional[str] = None
    grade_label: Optional[str] = None
    evaluation: Optional[str] = None


class InterviewPublic(BaseModel):
    """当前题与当场评测摘要。"""

    session_id: str
    status: str
    awaiting_answer: bool
    current_question: Optional[str] = None
    expected_points: Optional[list[str]] = None
    current_focus_name: Optional[str] = None
    intent: Optional[str] = None
    interview_stage: Optional[str] = None
    question_count: int
    completed_rounds: int
    elapsed_minutes: int
    last_grade: Optional[str] = None
    last_grade_label: Optional[str] = None
    last_eval_note: Optional[str] = None
    turns: list[InterviewTurnPublic] = Field(default_factory=list)


class ReportPublic(BaseModel):
    """总结评估。匹配用语与逐题用语分开。"""

    summary: str
    match_grade: str
    match_grade_label: str
    match_comment: str
    radar: list[dict]
    strengths: list[dict]
    weaknesses: list[dict]
    suggestions: list[dict]


class AsrPublic(BaseModel):
    """整段语音转写结果。"""

    text: str


def to_list_item(session: InterviewSession) -> InterviewListItem:
    return InterviewListItem(
        session_id=session.session_id,
        status=session.status.value,
        job_title=session.job.title,
        candidate_name=session.candidate.basic_info.name,
        current_focus_name=session.current_focus_name,
        question_count=session.question_count(),
        completed_rounds=completed_qa_rounds(session),
        elapsed_minutes=session.elapsed_minutes_since(),
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _clip_turn_text(text: str, limit: int = _MAX_TURN_ANSWER_CHARS) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def _build_turns(session: InterviewSession) -> list[InterviewTurnPublic]:
    """把扁平 history 收成已完成轮次，供侧栏回顾。"""
    turns: list[InterviewTurnPublic] = []
    pending: InterviewHistoryItem | None = None
    round_no = 0
    for item in session.history:
        if item.kind is HistoryKind.QUESTION:
            pending = item
            continue
        if item.kind is not HistoryKind.ANSWER or pending is None:
            continue
        round_no += 1
        grade = item.grade
        turns.append(
            InterviewTurnPublic(
                round=round_no,
                question=pending.text,
                focus_name=pending.focus_name,
                answer=_clip_turn_text(item.text),
                grade=grade.value if grade else None,
                grade_label=GRADE_LABELS.get(grade) if grade else None,
                evaluation=item.evaluation,
            )
        )
        pending = None
    return turns


def to_public(session: InterviewSession) -> InterviewPublic:
    points: list[str] | None = None
    for item in reversed(session.history):
        if item.kind is HistoryKind.QUESTION:
            points = list(item.expected_points or [])
            break
    grade = session.last_grade
    return InterviewPublic(
        session_id=session.session_id,
        status=session.status.value,
        awaiting_answer=session.awaiting_answer(),
        current_question=session.current_question,
        expected_points=points,
        current_focus_name=session.current_focus_name,
        intent=session.intent.value if session.intent else None,
        interview_stage=session.interview_stage.value,
        question_count=session.question_count(),
        completed_rounds=completed_qa_rounds(session),
        elapsed_minutes=session.elapsed_minutes_since(),
        last_grade=grade.value if grade else None,
        last_grade_label=GRADE_LABELS.get(grade) if grade else None,
        last_eval_note=session.last_eval_note,
        turns=_build_turns(session),
    )


def to_report_public(report: InterviewReport) -> ReportPublic:
    return ReportPublic(
        summary=report.summary,
        match_grade=report.match_grade.value,
        match_grade_label=MATCH_GRADE_LABELS[report.match_grade],
        match_comment=report.match_comment,
        radar=[axis.model_dump(mode="json") for axis in report.radar],
        strengths=[item.model_dump(mode="json") for item in report.strengths],
        weaknesses=[item.model_dump(mode="json") for item in report.weaknesses],
        suggestions=[item.model_dump(mode="json") for item in report.suggestions],
    )
