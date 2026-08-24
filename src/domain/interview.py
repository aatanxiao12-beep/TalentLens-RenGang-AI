"""一场面试对应一条 InterviewSession。

对齐 MockMate：session_id + 开场快照 + 扁平 history + 当前题 + 时长。
开面前冻住 CandidateProfile / JobProfile / MatchReport。

节奏字段给 LangGraph 用。下一跳由评测模型给出 InterviewRoute，代码先校验枚举再套硬规则（每方向最多两题、满 8 轮才允许模型 end、超时且满 8 轮则评完即结束）。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.candidate import CandidateProfile
from src.domain.grade import EvidenceGrade
from src.domain.job import JobProfile
from src.domain.match import MatchReport
from src.domain.report import InterviewReport


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_session_id() -> str:
    """12 位 hex，与 MockMate 的 session_id 形式一致。"""
    return uuid.uuid4().hex[:12]


class InterviewStatus(str, Enum):
    """会话生命周期。不是胜任力等级。"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class InterviewIntent(str, Enum):
    """校正后写给出题模型的意图。原始建议来自评测模型。"""

    OPEN = "open"
    FOLLOW_UP = "follow_up"
    SWITCH = "switch"
    WRAP_UP = "wrap_up"


class InterviewRoute(str, Enum):
    """评测模型允许输出的下一跳。与图上 ask / END 的边对应。"""

    FOLLOW_UP = "follow_up"
    SWITCH = "switch"
    WRAP_UP = "wrap_up"
    END = "end"


class InterviewStage(str, Enum):
    """同场面试阶段：基础人岗对照 → 可选情景综合（固定两轮）。"""

    BASIC = "basic"
    SCENARIO = "scenario"


class HistoryKind(str, Enum):
    """history 条目类型，对齐 MockMate 的 type=question/answer。"""

    QUESTION = "question"
    ANSWER = "answer"


class ActiveScenario(BaseModel):
    """情景综合阶段锁定的一条企业情景（一场只选一次）。"""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(..., min_length=1)
    scenario_id: Optional[str] = None
    title: Optional[str] = None
    snippet: str = Field(..., min_length=1)
    expected_point_hints: list[str] = Field(default_factory=list)
    score: Optional[float] = None


class InterviewHistoryItem(BaseModel):
    """会话记忆中的一条。回答可带本轮程度等级。"""

    model_config = ConfigDict(extra="forbid")

    kind: HistoryKind  # question 或 answer
    text: str = Field(..., min_length=1)  # 题干或回答原文
    created_at: datetime = Field(default_factory=_utc_now)  # 写入时间
    focus_name: Optional[str] = None  # 本题所属方向；回答可空
    focus_target: Optional[str] = None  # 本题考察目标；回答可空
    expected_points: Optional[list[str]] = None  # 本题应覆盖的要点，仅问题有
    rag_chunk_id: Optional[str] = None  # 情景题溯源；仅问题有
    grade: Optional[EvidenceGrade] = None  # 本轮程度等级，仅回答有
    evaluation: Optional[str] = None  # 本轮评语，仅回答有
    shallow: Optional[bool] = None  # 由等级推导：none/shallow 为 true


class InterviewSession(BaseModel):
    """一场面试的完整会话。一条记录对应一次面试。"""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(..., min_length=1)  # 本场面试 id
    status: InterviewStatus = InterviewStatus.PENDING  # 会话状态，不是胜任力等级
    candidate: CandidateProfile  # 开场冻住的简历画像
    job: JobProfile  # 开场冻住的岗位画像
    match: MatchReport  # 开场冻住的人岗对照
    history: list[InterviewHistoryItem] = Field(default_factory=list)  # 扁平问答记忆
    current_question: Optional[str] = None  # 当前待回答的题干
    current_index: int = Field(default=0, ge=0)  # 已问出的题序号，从 0 起
    max_duration_minutes: int = Field(default=40, ge=1, le=180)  # 时长上限（分钟）
    wrap_up_threshold_minutes: int = Field(default=35, ge=1, le=180)  # 建议开始收尾的分钟数；路由暂未使用
    elapsed_minutes: int = Field(default=0, ge=0)  # 调用方传入的已用时长
    created_at: datetime = Field(default_factory=_utc_now)  # 创建时间
    updated_at: datetime = Field(default_factory=_utc_now)  # 最近一次写入时间
    completed_at: Optional[datetime] = None  # 结束时间；未结束则为空
    notes: Optional[str] = None  # 人工备注
    intent: Optional[InterviewIntent] = None  # 校正后的出题意图：open / follow_up / switch / wrap_up
    current_focus_name: Optional[str] = None  # 当前锁定的考察方向名，ask 不得改写
    current_focus_target: Optional[str] = None  # 当前方向的考察目标（如 skill / gap）
    follow_ups_on_focus: int = Field(default=0, ge=0)  # 当前方向已追问次数
    last_grade: Optional[EvidenceGrade] = None  # 上一答程度等级，不是整场匹配等级
    last_eval_note: Optional[str] = None  # 上一答评语
    last_shallow: Optional[bool] = None  # 上一答是否偏浅（由等级推导）
    last_model_route: Optional[InterviewRoute] = None  # 评测模型建议的下一跳
    last_applied_route: Optional[InterviewRoute] = None  # 硬规则校正后实际执行的下一跳
    foci_asked: list[str] = Field(default_factory=list)  # 已经问过的方向名
    wrapped_up: bool = False  # 是否已经走过收尾问
    interview_stage: InterviewStage = InterviewStage.BASIC  # basic | scenario
    active_scenario: Optional[ActiveScenario] = None  # 情景综合锁定的 SCN
    scenario_done: bool = False  # 已完成两轮或因无库/未命中而跳过
    pending_scenario: bool = False  # clamp 决定切入情景，apply 时选 SCN
    report: Optional[InterviewReport] = None  # 面试结束后生成的总结，生成一次后复用

    @field_validator("session_id")
    @classmethod
    def _session_id(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("session_id 不能为空")
        return text

    def awaiting_answer(self) -> bool:
        """上一句是问题、候选人尚未作答。"""
        if not self.history:
            return bool(self.current_question)
        return self.history[-1].kind == HistoryKind.QUESTION

    def question_count(self) -> int:
        return sum(1 for item in self.history if item.kind == HistoryKind.QUESTION)

    def elapsed_minutes_since(self, now: datetime | None = None) -> int:
        """按 created_at 计算已用分钟。已结束则用 completed_at 封顶，避免列表里分钟数一直涨。"""
        created = self.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if self.completed_at is not None:
            end = self.completed_at
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
        else:
            end = now or _utc_now()
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
        return max(0, int((end - created).total_seconds() // 60))


def create_interview_session(
    candidate: CandidateProfile,
    job: JobProfile,
    match: MatchReport,
    *,
    max_duration_minutes: int = 40,
    wrap_up_threshold_minutes: int = 35,
    session_id: Optional[str] = None,
) -> InterviewSession:
    """开一场新面试：冻住三份画像，history 为空。不调用 LLM。"""
    now = _utc_now()
    threshold = min(wrap_up_threshold_minutes, max_duration_minutes)
    return InterviewSession(
        session_id=session_id or new_session_id(),
        status=InterviewStatus.PENDING,
        candidate=candidate,
        job=job,
        match=match,
        max_duration_minutes=max_duration_minutes,
        wrap_up_threshold_minutes=threshold,
        created_at=now,
        updated_at=now,
    )
