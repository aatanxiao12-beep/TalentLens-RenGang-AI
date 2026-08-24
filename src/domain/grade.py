"""当场表现与总结评估共用的五级程度。不是百分制分数。"""

from __future__ import annotations

from enum import Enum


class EvidenceGrade(str, Enum):
    """证据充分程度。面试逐题、总结雷达轴与 match_grade 共用。"""

    NONE = "none"  # 空白、跑题、拒绝
    SHALLOW = "shallow"  # 口号或结论，无做法
    PARTIAL = "partial"  # 有切题事实，缺步骤或可核验细节
    CLEAR = "clear"  # 能讲清自己做了什么、怎么做的
    VERIFIED = "verified"  # 切题且可核验（步骤、指标、取舍或踩坑）


SHALLOW_GRADES = frozenset({EvidenceGrade.NONE, EvidenceGrade.SHALLOW})

GRADE_LABELS = {
    EvidenceGrade.NONE: "不足",
    EvidenceGrade.SHALLOW: "偏浅",
    EvidenceGrade.PARTIAL: "一般",
    EvidenceGrade.CLEAR: "良好",
    EvidenceGrade.VERIFIED: "扎实",
}

# 总结评估（岗位匹配 / 雷达）用语。面试逐题仍用 GRADE_LABELS。
MATCH_GRADE_LABELS = {
    EvidenceGrade.NONE: "不匹配",
    EvidenceGrade.SHALLOW: "较弱",
    EvidenceGrade.PARTIAL: "一般",
    EvidenceGrade.CLEAR: "良好",
    EvidenceGrade.VERIFIED: "优秀",
}

GRADE_ORDER = (
    EvidenceGrade.NONE,
    EvidenceGrade.SHALLOW,
    EvidenceGrade.PARTIAL,
    EvidenceGrade.CLEAR,
    EvidenceGrade.VERIFIED,
)


def parse_evidence_grade(value: object) -> EvidenceGrade:
    """只接受五级枚举字符串。非法值抛 ValueError，由上层 retry。"""
    if isinstance(value, EvidenceGrade):
        return value
    text = str(value or "").strip().lower().replace("-", "_")
    try:
        return EvidenceGrade(text)
    except ValueError:
        allowed = ", ".join(item.value for item in EvidenceGrade)
        raise ValueError(f"非法 grade={value!r}，只能是 {allowed}") from None


def grade_is_shallow(grade: EvidenceGrade | None) -> bool:
    return grade in SHALLOW_GRADES


def grade_bar_units(grade: EvidenceGrade) -> int:
    """展示用 1–5 格，不是百分制分数。"""
    return GRADE_ORDER.index(grade) + 1
