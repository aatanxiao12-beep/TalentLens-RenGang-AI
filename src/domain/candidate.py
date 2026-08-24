"""简历解析结果的领域模型。只存简历事实，缺项保持空，禁止推断、禁止能力评价。"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ProfileStatus(str, Enum):
    """画像状态：草稿 / 候选人确认后冻结。"""

    DRAFT = "draft"
    CONFIRMED = "confirmed"


class DatePrecision(str, Enum):
    """日期精度。禁止把「2023」补成 2023-01-01。"""

    YEAR = "year"
    MONTH = "month"
    DAY = "day"
    UNKNOWN = "unknown"


class DegreeLevel(str, Enum):
    """学历内部枚举。无法判断时不要填，不要猜。"""

    BACHELOR = "bachelor"
    MASTER = "master"
    PHD = "phd"


class ResumeDate(BaseModel):
    """简历日期。raw 必须是原文；normalized 由 Normalizer 填写。"""

    model_config = ConfigDict(extra="forbid")

    raw: str = Field(..., min_length=1, description="原文，如 2023.07 / 至今")
    year: Optional[int] = Field(default=None, ge=1900, le=2100)
    month: Optional[int] = Field(default=None, ge=1, le=12)
    day: Optional[int] = Field(default=None, ge=1, le=31)
    precision: DatePrecision = DatePrecision.UNKNOWN
    is_present: bool = False
    normalized: Optional[str] = Field(
        default=None,
        description="统一表示：2023 / 2023-07 / 2023-07-15；至今则为空",
    )


class BasicInfo(BaseModel):
    """姓名与联系方式等。email/phone 只放画像，不进独立联系人表。"""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    years_of_experience: Optional[float] = None
    current_title: Optional[str] = None
    target_role: Optional[str] = None


class Education(BaseModel):
    """一条教育经历。规则抽不到则空。"""

    model_config = ConfigDict(extra="forbid")

    institution: Optional[str] = None
    college: Optional[str] = None
    degree: Optional[str] = None
    degree_level: Optional[DegreeLevel] = None
    major: Optional[str] = None
    minor: Optional[str] = None
    start: Optional[ResumeDate] = None
    end: Optional[ResumeDate] = None
    gpa: Optional[str] = None
    ranking: Optional[str] = None
    coursework: list[str] = Field(default_factory=list)
    honors: list[str] = Field(default_factory=list)
    thesis: Optional[str] = None


class Experience(BaseModel):
    """一条工作 / 实习经历。"""

    model_config = ConfigDict(extra="forbid")

    company: Optional[str] = None
    department: Optional[str] = None
    position: Optional[str] = None
    employment_type: Optional[str] = None
    location: Optional[str] = None
    start: Optional[ResumeDate] = None
    end: Optional[ResumeDate] = None
    description: Optional[str] = None
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class Project(BaseModel):
    """一条项目经历。"""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    role: Optional[str] = None
    organization: Optional[str] = None
    start: Optional[ResumeDate] = None
    end: Optional[ResumeDate] = None
    description: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    url: Optional[str] = None


class Skill(BaseModel):
    """一项技能。只存名称，不做熟练度 / 能力等级。"""

    model_config = ConfigDict(extra="forbid")

    name: str
    category: Optional[str] = None
    context: Optional[str] = None


class Certification(BaseModel):
    """证书 / 资格。"""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    issuer: Optional[str] = None
    issue_date: Optional[ResumeDate] = None
    expiry_date: Optional[ResumeDate] = None
    credential_id: Optional[str] = None
    credential_url: Optional[str] = None


class Award(BaseModel):
    """获奖 / 荣誉。"""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    issuer: Optional[str] = None
    date: Optional[ResumeDate] = None
    description: Optional[str] = None


class Research(BaseModel):
    """科研经历 / 课题。"""

    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = None
    role: Optional[str] = None
    organization: Optional[str] = None
    start: Optional[ResumeDate] = None
    end: Optional[ResumeDate] = None
    description: Optional[str] = None
    methods: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)


class CampusExperience(BaseModel):
    """校园经历 / 学生工作。不是学历，也不是公司实习。"""

    model_config = ConfigDict(extra="forbid")

    organization: Optional[str] = None
    position: Optional[str] = None
    activity: Optional[str] = None
    start: Optional[ResumeDate] = None
    end: Optional[ResumeDate] = None
    description: Optional[str] = None
    achievements: list[str] = Field(default_factory=list)


class Publication(BaseModel):
    """论文 / 专利等发表。字段可残缺。"""

    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = None
    type: Optional[str] = None
    venue: Optional[str] = None
    date: Optional[ResumeDate] = None
    authorship: Optional[str] = None
    url: Optional[str] = None


class Language(BaseModel):
    """语言能力。proficiency / score 只回显简历原文，不是能力评分。"""

    model_config = ConfigDict(extra="forbid")

    language: Optional[str] = None
    proficiency: Optional[str] = None
    certification: Optional[str] = None
    score: Optional[str] = None


class SocialLinks(BaseModel):
    """公开主页。只存简历里写明的链接。"""

    model_config = ConfigDict(extra="forbid")

    github: Optional[str] = None
    linkedin: Optional[str] = None
    personal_website: Optional[str] = None
    portfolio: Optional[str] = None
    blog: Optional[str] = None


class UnmappedBlock(BaseModel):
    """unmapped：对不上当前槽位的原文块。留给语义填槽，不丢弃。"""

    model_config = ConfigDict(extra="forbid")

    block_id: str
    text: str
    section: Optional[str] = None
    reason: Optional[str] = None


class ExtractionWarning(BaseModel):
    """抽取过程提示。不是能力评价。"""

    model_config = ConfigDict(extra="forbid")

    code: Optional[str] = None
    message: str
    block_id: Optional[str] = None


class CandidateProfile(BaseModel):
    """宽简历事实模型。缺项保持空；对不上的原文进 unmapped_blocks。"""

    model_config = ConfigDict(extra="forbid")
    profile_id: Optional[str] = None
    candidate_id: Optional[str] = None
    resume_id: Optional[str] = None
    status: ProfileStatus = ProfileStatus.DRAFT
    basic_info: BasicInfo = Field(default_factory=BasicInfo)
    summary: Optional[str] = None
    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    awards: list[Award] = Field(default_factory=list)
    research: list[Research] = Field(default_factory=list)
    campus_experience: list[CampusExperience] = Field(default_factory=list)
    publications: list[Publication] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    social_links: SocialLinks = Field(default_factory=SocialLinks)
    unmapped_blocks: list[UnmappedBlock] = Field(default_factory=list)  # 填槽后仍未入槽的原文
    extraction_warnings: list[ExtractionWarning] = Field(default_factory=list)
    extraction_notes: Optional[str] = None
