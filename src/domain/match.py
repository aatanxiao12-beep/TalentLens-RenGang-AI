"""人岗匹配报告。只对照 CandidateProfile 与 JobProfile，不打总分。

covered_must 表示简历声称具备 JD 硬性技能，不是面试免考名单。
interview_tasks 是给后续出题模型的参考焦点，不是出题白名单。
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InterviewTaskTarget(str, Enum):
    """参考焦点来自哪一档。不是限制只能问这一档。"""

    COVERED_MUST = "covered_must"
    TO_VERIFY = "to_verify"
    GAP = "gap"


_TASK_TARGETS = {item.value for item in InterviewTaskTarget}


class CoveredMust(BaseModel):
    """JD 硬性技能在简历里有对应表述。面试仍应核实实际能力。"""

    model_config = ConfigDict(extra="ignore")

    name: str
    kind: Optional[str] = None
    job_quote: Optional[str] = None
    resume_quote: Optional[str] = None
    note: Optional[str] = None


class Gap(BaseModel):
    """JD 写了、简历侧看不到对应证据。"""

    model_config = ConfigDict(extra="ignore")

    name: str
    kind: Optional[str] = None
    priority: str = Field(default="must", description="must 或 preferred")
    job_quote: Optional[str] = None
    note: Optional[str] = None

    @field_validator("priority", mode="before")
    @classmethod
    def _priority(cls, value: object) -> object:
        text = str(value or "must").strip().lower()
        return text if text in {"must", "preferred"} else "must"


class ToVerify(BaseModel):
    """简历提到了，但深度 / 角色 / 结果不明。"""

    model_config = ConfigDict(extra="ignore")

    name: str
    kind: Optional[str] = None
    resume_quote: Optional[str] = None
    why: str
    probe: Optional[str] = Field(
        default=None,
        description="参考追问方向，不是完整面试题",
    )


class InterviewTask(BaseModel):
    """一条出题参考焦点。后续面试模型可围绕它出题，也可问清单外的相关问题。"""

    model_config = ConfigDict(extra="ignore")

    target: InterviewTaskTarget
    name: str
    reason: str
    probe: Optional[str] = Field(
        default=None,
        description="参考追问方向，不是完整面试题",
    )

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, value: object) -> object:
        if isinstance(value, InterviewTaskTarget):
            return value
        raw = getattr(value, "value", value)
        text = str(raw or "").strip().lower()
        if text in _TASK_TARGETS:
            return text
        return InterviewTaskTarget.TO_VERIFY


class MatchReport(BaseModel):
    """人岗对照结果。禁止 fit_score / 胜任力分。"""

    model_config = ConfigDict(extra="ignore")

    covered_must: list[CoveredMust] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)
    to_verify: list[ToVerify] = Field(default_factory=list)
    interview_tasks: list[InterviewTask] = Field(
        default_factory=list,
        description="出题参考焦点：待核实 → 已声称的 must → must 缺口 → preferred 缺口",
    )
    interview_guidance: Optional[str] = Field(
        default=None,
        description="给面试模型的引导：任务书是参考，出题不限于此",
    )
    notes: Optional[str] = None

    @field_validator("covered_must", "gaps", "to_verify", "interview_tasks", mode="before")
    @classmethod
    def _ensure_list(cls, value: object) -> object:
        return [] if value is None else value
