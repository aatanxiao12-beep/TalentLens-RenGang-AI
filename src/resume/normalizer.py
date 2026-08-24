"""把 Parser 草稿收成系统内部格式。不做能力映射。"""

from __future__ import annotations

import re
from typing import Optional

from src.domain.candidate import (
    BasicInfo,
    CandidateProfile,
    DatePrecision,
    DegreeLevel,
    Education,
    Experience,
    Project,
    ResumeDate,
    Skill,
)
from src.resume.lexicon import PRESENT_DATES, SKILL_SPLIT

_MONTH_EN = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

# 去掉点号/空格后再查；专科/高职等不在表里就不映射
_DEGREE_MAP = {
    "本科": DegreeLevel.BACHELOR,
    "学士": DegreeLevel.BACHELOR,
    "bachelor": DegreeLevel.BACHELOR,
    "bachelors": DegreeLevel.BACHELOR,
    "bs": DegreeLevel.BACHELOR,
    "bsc": DegreeLevel.BACHELOR,
    "硕士": DegreeLevel.MASTER,
    "研究生": DegreeLevel.MASTER,
    "master": DegreeLevel.MASTER,
    "masters": DegreeLevel.MASTER,
    "ms": DegreeLevel.MASTER,
    "msc": DegreeLevel.MASTER,
    "博士": DegreeLevel.PHD,
    "phd": DegreeLevel.PHD,
    "doctor": DegreeLevel.PHD,
}


def tidy_text(value: str) -> str:
    """去掉首尾空白、压缩中间重复空格。空串保持空串。"""
    return " ".join(value.split())


def map_degree(raw: str) -> Optional[DegreeLevel]:
    """无法确定则返回 None，禁止猜测。"""
    key = re.sub(r"[.\s'’]+", "", tidy_text(raw).lower())
    key = key.replace("在读", "")
    return _DEGREE_MAP.get(key)


def parse_normalized_date(raw: str) -> ResumeDate:
    """从原文解析统一日期。只有年到年，有月到月，禁止补 01-01。"""
    original = raw.strip()
    if original.lower() in PRESENT_DATES:
        return ResumeDate(
            raw=original,
            precision=DatePrecision.UNKNOWN,
            is_present=True,
            normalized=None,
        )

    text = original
    year: Optional[int] = None
    month: Optional[int] = None
    day: Optional[int] = None

    m = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月(?:\s*(\d{1,2})\s*日)?", text)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if m.group(3):
            day = int(m.group(3))
    if year is None:
        m = re.search(r"(\d{4})[./-](\d{1,2})(?:[./-](\d{1,2}))?", text)
        if m:
            year, month = int(m.group(1)), int(m.group(2))
            if m.group(3):
                day = int(m.group(3))
    if year is None:
        m = re.search(r"([A-Za-z]+)\.?\s+(\d{4})", text)
        if m and m.group(1).lower() in _MONTH_EN:
            month = _MONTH_EN[m.group(1).lower()]
            year = int(m.group(2))
    if year is None:
        m = re.search(r"(\d{4})", text)
        if m:
            year = int(m.group(1))

    if day is not None and month is not None and year is not None:
        precision = DatePrecision.DAY
        normalized = f"{year:04d}-{month:02d}-{day:02d}"
    elif month is not None and year is not None:
        precision = DatePrecision.MONTH
        normalized = f"{year:04d}-{month:02d}"
    elif year is not None:
        precision = DatePrecision.YEAR
        normalized = f"{year:04d}"
    else:
        precision = DatePrecision.UNKNOWN
        normalized = None

    return ResumeDate(
        raw=original,
        year=year,
        month=month,
        day=day,
        precision=precision,
        is_present=False,
        normalized=normalized,
    )


def _norm_str(item: Optional[str]) -> Optional[str]:
    if item is None:
        return None
    cleaned = tidy_text(item)
    return cleaned or None


def _norm_date(item: Optional[ResumeDate]) -> Optional[ResumeDate]:
    if item is None:
        return None
    return parse_normalized_date(item.raw)


class Normalizer:
    """Parser 草稿 → 统一字段。不做 Competency Mapping。"""

    def normalize(self, draft: CandidateProfile) -> CandidateProfile:
        profile = draft.model_copy(deep=True)
        profile.basic_info = self._basic(profile.basic_info)
        profile.education = [self._education(e) for e in profile.education]
        profile.experience = [self._experience(e) for e in profile.experience]
        profile.projects = [self._project(p) for p in profile.projects]
        profile.skills = self._skills(profile.skills)
        profile.summary = _norm_str(profile.summary)
        if profile.extraction_notes:
            profile.extraction_notes = tidy_text(profile.extraction_notes) or None
        return profile

    def _basic(self, info: BasicInfo) -> BasicInfo:
        name = _norm_str(info.name)
        if name is not None:
            name = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", name)
        return info.model_copy(
            update={
                "name": name,
                "email": _norm_str(info.email),
                "phone": _norm_str(info.phone),
                "location": _norm_str(info.location),
                "current_title": _norm_str(info.current_title),
                "target_role": tidy_text(info.target_role) if info.target_role else None,
            }
        )

    def _education(self, edu: Education) -> Education:
        degree = _norm_str(edu.degree)
        level = map_degree(degree) if degree else None
        return edu.model_copy(
            update={
                "institution": _norm_str(edu.institution),
                "college": _norm_str(edu.college),
                "degree": degree,
                "degree_level": level,
                "major": _norm_str(edu.major),
                "minor": _norm_str(edu.minor),
                "start": _norm_date(edu.start),
                "end": _norm_date(edu.end),
                "gpa": _norm_str(edu.gpa),
                "ranking": _norm_str(edu.ranking),
                "thesis": _norm_str(edu.thesis),
            }
        )

    def _experience(self, exp: Experience) -> Experience:
        return exp.model_copy(
            update={
                "company": _norm_str(exp.company),
                "department": _norm_str(exp.department),
                "position": _norm_str(exp.position),
                "employment_type": _norm_str(exp.employment_type),
                "location": _norm_str(exp.location),
                "start": _norm_date(exp.start),
                "end": _norm_date(exp.end),
                "description": _norm_str(exp.description),
            }
        )

    def _project(self, project: Project) -> Project:
        return project.model_copy(
            update={
                "name": _norm_str(project.name),
                "role": _norm_str(project.role),
                "organization": _norm_str(project.organization),
                "start": _norm_date(project.start),
                "end": _norm_date(project.end),
                "description": _norm_str(project.description),
                "url": _norm_str(project.url),
            }
        )

    def _skills(self, skills: list[Skill]) -> list[Skill]:
        """再按分隔符切开，去空白、去空串、按小写去重。"""
        result: list[Skill] = []
        seen: set[str] = set()
        for skill in skills:
            parts = SKILL_SPLIT.split(skill.name)
            if len(parts) == 1:
                parts = [skill.name]
            for part in parts:
                name = tidy_text(part)
                if not name:
                    continue
                key = name.lower()
                if key in seen:
                    continue
                seen.add(key)
                result.append(
                    Skill(
                        name=name,
                        category=tidy_text(skill.category) if skill.category else None,
                        context=skill.context,
                    )
                )
        return result
