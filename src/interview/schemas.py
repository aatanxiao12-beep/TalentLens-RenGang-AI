"""面试 LLM 的输入输出形状。"""

from __future__ import annotations

from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.grade import EvidenceGrade, parse_evidence_grade
from src.domain.interview import InterviewRoute


class AskProposal(BaseModel):
    """出题提案。题目 + 本题应覆盖的要点；焦点与下一跳由会话/路由节点决定。"""

    model_config = ConfigDict(extra="ignore")

    question: str = Field(..., min_length=1)
    expected_points: list[Annotated[str, Field(min_length=2, max_length=40)]] = Field(
        ...,
        min_length=2,
        max_length=3,
        description="本题应覆盖的 2–3 条短要点，评测按此定级",
    )

    @field_validator("expected_points", mode="before")
    @classmethod
    def _strip_points(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        return [str(item).strip() if item is not None else "" for item in value]


class AnswerEvaluation(BaseModel):
    """对本轮回答定五级程度，并给出合法的下一跳。"""

    model_config = ConfigDict(extra="ignore")

    grade: EvidenceGrade
    comment: str = Field(default="", description="一两句说明为何落在该级")
    next_route: InterviewRoute
    route_reason: Optional[str] = Field(
        default=None,
        description="为何选这一跳，供代码日志核对",
    )

    @field_validator("grade", mode="before")
    @classmethod
    def _grade(cls, value: object) -> object:
        return parse_evidence_grade(value)

    @field_validator("next_route", mode="before")
    @classmethod
    def _next_route(cls, value: object) -> object:
        if isinstance(value, InterviewRoute):
            return value
        text = str(value or "").strip().lower().replace("-", "_")
        try:
            return InterviewRoute(text)
        except ValueError:
            allowed = ", ".join(item.value for item in InterviewRoute)
            raise ValueError(f"非法 next_route={value!r}，只能是 {allowed}") from None
