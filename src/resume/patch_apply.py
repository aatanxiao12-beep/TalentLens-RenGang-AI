"""把 ProfilePatch 应用到画像。只填空槽，校验 source 回源。

写入纯值，不把 source 挂到 CandidateProfile 上。
"""

from __future__ import annotations

from typing import Any

from src.domain.candidate import (
    Award,
    CampusExperience,
    CandidateProfile,
    Certification,
    Education,
    Experience,
    Language,
    Project,
    Publication,
    Research,
    ResumeDate,
    Skill,
    UnmappedBlock,
)
from src.resume.patch import PatchOperation, ProfilePatchSet
from src.resume.slots import APPEND_ROOT, path_allowed
from src.utils.logger import get_logger

logger = get_logger("resume.patch")

_DATE_FIELDS = {"start", "end", "issue_date", "expiry_date", "date"}
_ITEM_MODELS = {
    "education": Education,
    "experience": Experience,
    "projects": Project,
    "certifications": Certification,
    "awards": Award,
    "research": Research,
    "campus_experience": CampusExperience,
    "publications": Publication,
    "languages": Language,
}


def _norm(text: str) -> str:
    return "".join(text.split())


def quote_in_corpus(quote: str, corpus: str) -> bool:
    """source.text 必须是原文子串（忽略空白差异）。"""
    if not quote or not quote.strip():
        return False
    return _norm(quote) in _norm(corpus)


def _corpus(resume_text: str, leftover: list[UnmappedBlock]) -> str:
    return resume_text + "\n" + "\n".join(b.text for b in leftover)


def _plain_field(name: str, value: Any) -> Any:
    """补丁 value → 画像叶子。日期只保留 raw，交给后续 Normalizer。"""
    if name == "years_of_experience":
        return float(value)
    if name in _DATE_FIELDS:
        if isinstance(value, dict):
            raw = value.get("raw") or value.get("value") or ""
        else:
            raw = str(value)
        return ResumeDate(raw=str(raw))
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return str(value).strip()


def _plain_list_item(root: str, value: Any) -> Any:
    if root == "skills":
        name = value if isinstance(value, str) else (value or {}).get("name")
        if isinstance(name, dict):
            name = name.get("value")
        if not name:
            raise ValueError("skill 缺少 name")
        return Skill(name=str(name).strip())
    model = _ITEM_MODELS[root]
    data = value if isinstance(value, dict) else {"name": value}
    fields: dict[str, Any] = {}
    for key, raw in data.items():
        if raw is None:
            continue
        fields[key] = _plain_field(key, raw)
    return model.model_validate(fields)


def _get(obj: Any, parts: list[str]) -> Any:
    cur = obj
    for part in parts:
        if part.isdigit():
            cur = cur[int(part)]
        else:
            cur = getattr(cur, part)
    return cur


def _set(obj: Any, parts: list[str], value: Any) -> None:
    cur = obj
    for part in parts[:-1]:
        if part.isdigit():
            cur = cur[int(part)]
        else:
            cur = getattr(cur, part)
    last = parts[-1]
    if last.isdigit():
        cur[int(last)] = value
    else:
        setattr(cur, last, value)


def _is_occupied(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, list):
        return False
    return True


def apply_patches(
    profile: CandidateProfile,
    leftover: list[UnmappedBlock],
    patch_set: ProfilePatchSet,
    resume_text: str,
) -> tuple[CandidateProfile, list[UnmappedBlock]]:
    """校验并应用补丁。已占用槽跳过；回源失败跳过。返回新画像与未使用 leftover。"""
    out = profile.model_copy(deep=True)
    used_ids: set[str] = set()
    corpus = _corpus(resume_text, leftover)
    leftover_by_id = {b.block_id: b for b in leftover}

    for patch in patch_set.patches:
        if not path_allowed(patch.path, patch.operation):
            logger.debug("patch skipped path not allowed: %s %s", patch.operation, patch.path)
            continue
        if not quote_in_corpus(patch.source.text, corpus):
            logger.debug("patch skipped quote not in corpus: %s", patch.path)
            continue
        if patch.source.block_id and patch.source.block_id not in leftover_by_id:
            # block_id 可选；对不上也不因此整单失败
            pass
        try:
            if patch.operation == PatchOperation.SET:
                current = _get(out, patch.path.split("."))
                if _is_occupied(current):
                    logger.debug("patch skipped slot occupied: %s", patch.path)
                    continue
                leaf = patch.path.rsplit(".", 1)[-1]
                _set(out, patch.path.split("."), _plain_field(leaf, patch.value))
            else:
                item = (
                    _plain_list_item(patch.path, patch.value)
                    if patch.path in APPEND_ROOT
                    else str(patch.value).strip()
                )
                lst = _get(out, patch.path.split("."))
                if not isinstance(lst, list):
                    logger.debug("patch skipped append target not list: %s", patch.path)
                    continue
                lst.append(item)
        except Exception as exc:
            logger.debug("patch skipped apply error path=%s: %s", patch.path, exc)
            continue
        if patch.source.block_id:
            used_ids.add(patch.source.block_id)
        else:
            for block in leftover:
                if quote_in_corpus(patch.source.text, block.text):
                    used_ids.add(block.block_id)

    remaining = [b for b in leftover if b.block_id not in used_ids]
    return out, remaining
