"""岗位画像领域模型。

由 JD 文本 + 岗位名称经 LLM 一次抽出，只存岗位事实与结构化要求。
缺项保持空；禁止胜任力打分、技能等级、人岗匹配分。
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RoleFamily(str, Enum):
    """岗位族。覆盖新一代信息技术常见方向，无法判断时用 other。"""

    ALGORITHM = "algorithm"  # 人工智能 / 机器学习算法
    ML_ENGINEERING = "ml_engineering"  # 算法工程 / MLOps
    BACKEND = "backend"
    FRONTEND = "frontend"
    FULLSTACK = "fullstack"
    MOBILE = "mobile"
    DATA = "data"  # 数据开发 / 大数据
    DATA_SCIENCE = "data_science"
    PRODUCT = "product"
    DESIGN = "design"
    QA = "qa"
    SRE = "sre"
    SECURITY = "security"
    RESEARCH = "research"
    OTHER = "other"


class Seniority(str, Enum):
    """资历档。只根据职称与 JD 表述判断，不要用年限硬套。"""

    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    STAFF = "staff"
    LEAD = "lead"
    PRINCIPAL = "principal"
    UNKNOWN = "unknown"


class RequirementPriority(str, Enum):
    """要求优先级。must = 硬性；preferred = 加分 / 优先。"""

    MUST = "must"
    PREFERRED = "preferred"


class SkillKind(str, Enum):
    """技能种类。产品岗可用 product / methodology；算法岗可用 algorithm。"""

    LANGUAGE = "language"
    FRAMEWORK = "framework"
    INFRA = "infra"
    ALGORITHM = "algorithm"
    DATA = "data"
    TOOL = "tool"
    DOMAIN = "domain"
    PRODUCT = "product"
    METHODOLOGY = "methodology"
    SOFT = "soft"
    OTHER = "other"


class SkillRequirement(BaseModel):
    """一条技能或能力要求。name 用通行叫法；note 只放原文补充。"""

    model_config = ConfigDict(extra="ignore")

    name: str
    kind: SkillKind = SkillKind.OTHER
    priority: RequirementPriority = RequirementPriority.MUST
    note: Optional[str] = None

    @field_validator("kind", mode="before")
    @classmethod
    def _kind(cls, value: object) -> object:
        if value is None:
            return SkillKind.OTHER
        try:
            return SkillKind(value)
        except ValueError:
            return SkillKind.OTHER

    @field_validator("priority", mode="before")
    @classmethod
    def _priority(cls, value: object) -> object:
        if value is None:
            return RequirementPriority.MUST
        try:
            return RequirementPriority(value)
        except ValueError:
            return RequirementPriority.MUST


class JobResponsibility(BaseModel):
    """一条职责。text 尽量贴近原文，允许轻度归纳，禁止扩写。"""

    model_config = ConfigDict(extra="ignore")

    text: str
    category: Optional[str] = Field(
        default=None,
        description="如 delivery / collaboration / research / operations / stakeholder",
    )


class EducationRequirement(BaseModel):
    """学历与专业要求。未写明则字段保持空。"""

    model_config = ConfigDict(extra="ignore")

    minimum_degree: Optional[str] = None
    majors: list[str] = Field(default_factory=list)
    notes: Optional[str] = None


class ExperienceRequirement(BaseModel):
    """年限与背景。min_years 仅在 JD 写了可解析数字时填写。"""

    model_config = ConfigDict(extra="ignore")

    min_years: Optional[float] = Field(default=None, ge=0, le=50)
    background: Optional[str] = None


class InterviewFocus(BaseModel):
    """后续面试可围绕的岗位焦点。不是评分公式，也不是面试题。"""

    model_config = ConfigDict(extra="ignore")

    topic: str
    reason: Optional[str] = None


class JobProfileDraft(BaseModel):
    """LLM 输出形状。不含调用方传入的原文。"""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(..., min_length=1, description="岗位名称，沿用输入，仅做空白与明显笔误整理")
    normalized_title: Optional[str] = Field(
        default=None,
        description="行业通用名，如 Java 后端工程师 / 推荐算法工程师 / 产品经理",
    )
    role_family: RoleFamily = RoleFamily.OTHER
    seniority: Seniority = Seniority.UNKNOWN
    summary: Optional[str] = Field(default=None, description="2–4 句岗位摘要，只根据 JD，不编造公司背景")
    team: Optional[str] = None
    locations: list[str] = Field(default_factory=list)
    employment_type: Optional[str] = Field(
        default=None,
        description="全职 / 实习 / 兼职 / 合同；未写明则 null",
    )
    work_mode: Optional[str] = Field(
        default=None,
        description="onsite / remote / hybrid；未写明则 null",
    )
    industry: Optional[str] = None
    domain: Optional[str] = Field(
        default=None,
        description="业务域，如推荐系统、企业协同、智能客服",
    )
    responsibilities: list[JobResponsibility] = Field(default_factory=list)
    skills: list[SkillRequirement] = Field(default_factory=list)
    education: EducationRequirement = Field(default_factory=EducationRequirement)
    experience: ExperienceRequirement = Field(default_factory=ExperienceRequirement)
    languages: list[str] = Field(default_factory=list)
    bonuses: list[str] = Field(default_factory=list, description="加分项原文或轻度归纳")
    constraints: list[str] = Field(
        default_factory=list,
        description="其它硬约束，如出差、驻场、安全审查",
    )
    typical_deliverables: list[str] = Field(
        default_factory=list,
        description="JD 写明或能从职责直接归纳的交付物",
    )
    interview_focus: list[InterviewFocus] = Field(default_factory=list)
    extraction_notes: Optional[str] = Field(
        default=None,
        description="不确定、互相矛盾或原文缺失处，供人工核对",
    )

    @field_validator("locations", "languages", "bonuses", "constraints", "typical_deliverables", mode="before")
    @classmethod
    def _ensure_str_list(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, str):
            text = value.strip()
            return [text] if text else []
        return value

    @field_validator("role_family", mode="before")
    @classmethod
    def _role_family(cls, value: object) -> object:
        if value is None or value == "":
            return RoleFamily.OTHER
        try:
            return RoleFamily(value)
        except ValueError:
            return RoleFamily.OTHER

    @field_validator("seniority", mode="before")
    @classmethod
    def _seniority(cls, value: object) -> object:
        if value is None or value == "":
            return Seniority.UNKNOWN
        try:
            return Seniority(value)
        except ValueError:
            return Seniority.UNKNOWN

    @field_validator("education", "experience", mode="before")
    @classmethod
    def _ensure_object(cls, value: object) -> object:
        if value is None or value == []:
            return {}
        return value

    @field_validator("responsibilities", mode="before")
    @classmethod
    def _coerce_responsibilities(cls, value: object) -> object:
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        items: list[object] = []
        for item in value:
            if isinstance(item, str):
                text = item.strip()
                if text:
                    items.append({"text": text})
            else:
                items.append(item)
        return items

    @field_validator("skills", mode="before")
    @classmethod
    def _coerce_skills(cls, value: object) -> object:
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        items: list[object] = []
        for item in value:
            if isinstance(item, str):
                name = item.strip()
                if name:
                    items.append({"name": name})
            else:
                items.append(item)
        return items

    @field_validator("interview_focus", mode="before")
    @classmethod
    def _coerce_focus(cls, value: object) -> object:
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        items: list[object] = []
        for item in value:
            if isinstance(item, str):
                topic = item.strip()
                if topic:
                    items.append({"topic": topic})
            else:
                items.append(item)
        return items


class JobProfile(JobProfileDraft):
    """完整岗位画像。source_* 由调用方写入，不要求模型输出。"""

    source_title: str = ""
    source_jd: str = ""
