"""面试结束后的评估报告。匹配与雷达用五级程度，不用百分制。"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.grade import EvidenceGrade, parse_evidence_grade


class RadarAxis(BaseModel):
    """雷达图的一条轴。grade 是该能力相对本岗位的匹配程度。"""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., min_length=1)  # 能力维度名，尽量对齐岗位焦点
    grade: EvidenceGrade  # 五级匹配：不匹配 / 较弱 / 一般 / 良好 / 优秀
    evidence: Optional[str] = None  # 一两句依据，来自面试或简历

    @field_validator("grade", mode="before")
    @classmethod
    def _grade(cls, value: object) -> object:
        return parse_evidence_grade(value)


class ReportPoint(BaseModel):
    """优势、劣势或建议的一条。"""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(..., min_length=1)  # 短标题
    detail: str = Field(..., min_length=1)  # 具体说明


class InterviewReport(BaseModel):
    """一场面试的总结评估。由总结 Agent 一次生成。"""

    model_config = ConfigDict(extra="ignore")

    summary: str = Field(..., min_length=1)  # 整场一两段总评
    match_grade: EvidenceGrade  # 岗位匹配：不匹配 / 较弱 / 一般 / 良好 / 优秀，不是逐题平均
    match_comment: str = Field(..., min_length=1)  # 匹配等级说明
    radar: list[RadarAxis] = Field(..., min_length=4, max_length=8)  # 能力雷达轴
    strengths: list[ReportPoint] = Field(..., min_length=1)  # 优势
    weaknesses: list[ReportPoint] = Field(..., min_length=1)  # 劣势 / 缺口
    suggestions: list[ReportPoint] = Field(..., min_length=1)  # 提升建议

    @field_validator("match_grade", mode="before")
    @classmethod
    def _match_grade(cls, value: object) -> object:
        return parse_evidence_grade(value)

    @field_validator("radar", "strengths", "weaknesses", "suggestions", mode="before")
    @classmethod
    def _ensure_list(cls, value: object) -> object:
        return [] if value is None else value
