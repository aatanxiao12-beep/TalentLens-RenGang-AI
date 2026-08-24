"""用关键词识别简历章节标题。不调用 LLM。"""

from __future__ import annotations

from enum import Enum

from src.resume.document import BlockType, DocumentBlock


class SectionName(str, Enum):
    """章节枚举。education/experience/projects/skills 进结构化字段；其余先作 leftover。"""
    PERSONAL = "personal"
    EDUCATION = "education"
    EXPERIENCE = "experience"
    PROJECTS = "projects"
    SKILLS = "skills"
    CERTIFICATIONS = "certifications"
    AWARDS = "awards"
    PUBLICATIONS = "publications"
    SUMMARY = "summary"
    CAMPUS = "campus"
    RESEARCH = "research"
    LANGUAGE = "language"


# 中英文常见标题；匹配前会去掉空白并转小写
_ALIASES: dict[SectionName, tuple[str, ...]] = {
    SectionName.PERSONAL: (
        "基本信息",
        "个人信息",
        "联系方式",
        "personal information",
        "personal info",
        "contact",
    ),
    SectionName.EDUCATION: (
        "教育经历",
        "教育背景",
        "教育",
        "学历",
        "education",
        "educational background",
    ),
    SectionName.EXPERIENCE: (
        "工作经历",
        "工作经验",
        "职业经历",
        "实习经历",
        "experience",
        "work experience",
        "employment",
    ),
    SectionName.PROJECTS: (
        "项目经历",
        "项目经验",
        "项目",
        "projects",
        "project experience",
    ),
    SectionName.SKILLS: (
        "专业技能",
        "技能特长",
        "技能",
        "技术栈",
        "skills",
        "technical skills",
    ),
    SectionName.CERTIFICATIONS: (
        "证书",
        "资格证书",
        "certifications",
        "certificates",
    ),
    SectionName.AWARDS: (
        "获奖经历",
        "获奖",
        "荣誉",
        "awards",
        "honors",
    ),
    SectionName.PUBLICATIONS: (
        "论文",
        "发表",
        "publications",
    ),
    SectionName.SUMMARY: (
        "个人总结",
        "自我评价",
        "个人简介",
        "简介",
        "summary",
        "profile",
    ),
    SectionName.CAMPUS: (
        "校园经历",
        "校园活动",
        "学生工作",
    ),
    SectionName.RESEARCH: (
        "科研经历",
        "科研项目",
    ),
    SectionName.LANGUAGE: (
        "语言能力",
    ),
}


def _norm(text: str) -> str:
    """去空白、转小写，便于「Work Experience」与「工作经历」同一套匹配。"""
    return "".join(text.lower().split())


_NORMALIZED: list[tuple[str, SectionName]] = []
for _name, _aliases in _ALIASES.items():
    for _alias in _aliases:
        _NORMALIZED.append((_norm(_alias), _name))
# 长标题优先，避免「教育」抢先匹配「教育经历」的归一化结果
_NORMALIZED.sort(key=lambda x: len(x[0]), reverse=True)


def match_section_title(text: str) -> SectionName | None:
    """整行像章节标题时返回枚举，否则 None。"""
    compact = _norm(text)
    if not compact or len(compact) > 24:
        return None
    for alias, name in _NORMALIZED:
        if compact == alias or compact.rstrip(":") == alias:
            return name
    return None


def looks_like_heading(block: DocumentBlock) -> bool:
    """抽取器标过标题，或短文本本身就是章节名。"""
    if block.block_type == BlockType.HEADING or block.heading_level:
        return True
    text = block.text.strip()
    return bool(text) and len(text) <= 16 and match_section_title(text) is not None
