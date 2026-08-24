"""CandidateProfile 可填槽位：空槽、可追加列表与 path 白名单。"""

from __future__ import annotations

from typing import Any

from src.domain.candidate import CandidateProfile, SocialLinks
from src.resume.patch import PatchOperation

SOCIAL = ("github", "linkedin", "personal_website", "portfolio", "blog")

# basic_info 由规则抽取，不开放给 LLM 填槽
SET_FIXED = frozenset(
    ["summary"] + [f"social_links.{name}" for name in SOCIAL]
)

# 单值槽：仅当当前为空时允许 set
_SET_LEAVES: dict[str, tuple[str, ...]] = {
    "education": (
        "institution",
        "college",
        "minor",
        "degree",
        "major",
        "gpa",
        "ranking",
        "thesis",
        "start",
        "end",
    ),
    "experience": (
        "company",
        "position",
        "department",
        "employment_type",
        "location",
        "description",
    ),
    "projects": ("name", "role", "organization", "url", "description"),
}
_APPEND_LEAVES: dict[str, tuple[str, ...]] = {
    "education": ("coursework", "honors"),
    "experience": ("achievements", "technologies"),
    "projects": ("achievements", "technologies"),
}

APPEND_ROOT_NAMES = (
    "education",
    "experience",
    "projects",
    "certifications",
    "awards",
    "research",
    "campus_experience",
    "publications",
    "languages",
    "skills",
)
APPEND_ROOT = frozenset(APPEND_ROOT_NAMES)


def _indexed_leaf(path: str, leaves: dict[str, tuple[str, ...]]) -> bool:
    parts = path.split(".")
    if len(parts) != 3 or not parts[1].isdigit():
        return False
    allowed = leaves.get(parts[0])
    return allowed is not None and parts[2] in allowed


def path_allowed(path: str, operation: PatchOperation) -> bool:
    """path 是否在填槽白名单内。"""
    if operation == PatchOperation.SET:
        return path in SET_FIXED or _indexed_leaf(path, _SET_LEAVES)
    return path in APPEND_ROOT or _indexed_leaf(path, _APPEND_LEAVES)


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, list):
        return len(value) == 0
    if isinstance(value, str):
        return not value.strip()
    return False


def empty_slots(profile: CandidateProfile) -> list[str]:
    """兼容旧调用：仅返回当前为空的 set 槽路径。"""
    return mapping_targets(profile)["set_if_empty"]


def mapping_targets(profile: CandidateProfile) -> dict[str, list[str]]:
    """告诉填槽模型：哪些空位可 set、哪些列表可 append（含已有项上追加）。"""
    set_if_empty: list[str] = []
    append_paths: list[str] = list(APPEND_ROOT_NAMES)

    if _is_empty(profile.summary):
        set_if_empty.append("summary")
    links = profile.social_links or SocialLinks()
    for name in SOCIAL:
        if _is_empty(getattr(links, name)):
            set_if_empty.append(f"social_links.{name}")

    for index, edu in enumerate(profile.education):
        for name in _SET_LEAVES["education"]:
            if _is_empty(getattr(edu, name)):
                set_if_empty.append(f"education.{index}.{name}")
        for name in _APPEND_LEAVES["education"]:
            append_paths.append(f"education.{index}.{name}")

    for index, exp in enumerate(profile.experience):
        for name in _SET_LEAVES["experience"]:
            if _is_empty(getattr(exp, name)):
                set_if_empty.append(f"experience.{index}.{name}")
        for name in _APPEND_LEAVES["experience"]:
            append_paths.append(f"experience.{index}.{name}")

    for index, proj in enumerate(profile.projects):
        for name in _SET_LEAVES["projects"]:
            if _is_empty(getattr(proj, name)):
                set_if_empty.append(f"projects.{index}.{name}")
        for name in _APPEND_LEAVES["projects"]:
            append_paths.append(f"projects.{index}.{name}")

    return {"set_if_empty": set_if_empty, "append": append_paths}
