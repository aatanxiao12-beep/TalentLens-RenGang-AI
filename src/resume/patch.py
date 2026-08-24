"""填槽补丁：Semantic Filler 的唯一输出。只出提案，不改库。"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class PatchOperation(str, Enum):
    """set 只填空槽；append 只往列表追加。"""

    SET = "set"
    APPEND = "append"


class FieldSource(BaseModel):
    """补丁的原文出处，只做回源校验，不写入 CandidateProfile。"""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, description="原文切片，禁止扩写")
    block_id: Optional[str] = None
    page: Optional[int] = Field(default=None, ge=1)


class ProfilePatch(BaseModel):
    """一条槽位补丁。value 必须能在 source.text 里找到依据。"""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., min_length=1, description="如 education.0.gpa / languages")
    operation: PatchOperation
    value: Any
    source: FieldSource


class ProfilePatchSet(BaseModel):
    """一次填槽的全部补丁。"""

    model_config = ConfigDict(extra="forbid")

    patches: list[ProfilePatch] = Field(default_factory=list)
    notes: Optional[str] = None
