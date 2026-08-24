"""发给 LLM 前去掉规则已抽出的个人信息（redact = 脱敏）。落槽校验仍用未脱敏原文。"""

from __future__ import annotations

import re

from src.domain.candidate import BasicInfo, UnmappedBlock
from src.resume.parser import EMAIL_RE, PHONE_RE

PLACEHOLDER = "[REDACTED]"  # 脱敏占位，模型不得引用这段去编造事实


def _name_pattern(name: str) -> str | None:
    """匹配带空格或不带空格的姓名，如 李明 / 李 明。"""
    chars = list("".join(name.split()))
    if len(chars) < 2:
        return None
    return r"\s*".join(re.escape(c) for c in chars)


def redact_text(text: str, info: BasicInfo) -> str:
    """去掉姓名 / 邮箱 / 电话。城市名易误伤经历正文，不在全文替换。"""
    if not text:
        return text
    out = EMAIL_RE.sub(PLACEHOLDER, text)
    if info.email:
        out = out.replace(info.email.strip(), PLACEHOLDER)
    out = PHONE_RE.sub(PLACEHOLDER, out)
    if info.phone:
        out = out.replace(info.phone.strip(), PLACEHOLDER)
    if info.name:
        pattern = _name_pattern(info.name)
        if pattern:
            out = re.sub(pattern, PLACEHOLDER, out)
    return out


def redact_value(obj: object, info: BasicInfo) -> object:
    """递归脱敏字符串，用于 JSON payload。"""
    if isinstance(obj, str):
        return redact_text(obj, info)
    if isinstance(obj, dict):
        return {key: redact_value(val, info) for key, val in obj.items()}
    if isinstance(obj, list):
        return [redact_value(item, info) for item in obj]
    return obj


def redact_leftover(blocks: list[UnmappedBlock], info: BasicInfo) -> list[dict[str, str | None]]:
    """leftover 同样脱敏；只把脱敏后的文本给模型。"""
    return [
        {
            "block_id": block.block_id,
            "text": redact_text(block.text, info),
            "section": block.section,
        }
        for block in blocks
    ]


def slim_unmapped_for_llm(
    blocks: list[UnmappedBlock] | list[dict[str, object]],
    info: BasicInfo,
) -> list[dict[str, str | None]]:
    """匹配/面试下发 unmapped 前脱敏，与填槽一致。"""
    slimmed: list[dict[str, str | None]] = []
    for raw in blocks:
        if isinstance(raw, UnmappedBlock):
            text = raw.text
            section = raw.section
        elif isinstance(raw, dict):
            text = str(raw.get("text") or "")
            section = raw.get("section")  # type: ignore[assignment]
        else:
            continue
        text = text.strip()
        if not text:
            continue
        slimmed.append(
            {
                "section": str(section) if section is not None else None,
                "text": redact_text(text, info),
            }
        )
    return slimmed
