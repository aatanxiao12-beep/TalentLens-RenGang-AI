"""DocumentIR：与文件格式无关的简历中间表示（Intermediate Representation）。

PDF / DOCX 抽取器输出本结构，后续 Parser 不再关心原文件类型。
这是简历管道内部对象，不是岗位/面试领域模型。
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SourceFormat(str, Enum):
    """来源格式。当前抽取器只产出 pdf / docx。"""

    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    UNKNOWN = "unknown"


class BlockType(str, Enum):
    """文本块类型。"""

    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE_CELL = "table_cell"
    OTHER = "other"


class DocumentBlock(BaseModel):
    """文档中的一块可见文本。"""

    model_config = ConfigDict(extra="forbid")

    block_id: str = Field(..., min_length=1)
    text: str
    block_type: BlockType = BlockType.PARAGRAPH
    order: int = Field(..., ge=0)
    page: Optional[int] = Field(default=None, ge=1)
    style: Optional[str] = None
    heading_level: Optional[int] = Field(default=None, ge=1, le=6)


class DocumentMetadata(BaseModel):
    """文档级元数据。"""

    model_config = ConfigDict(extra="forbid")

    source_format: SourceFormat = SourceFormat.UNKNOWN
    filename: Optional[str] = None
    page_count: Optional[int] = Field(default=None, ge=0)


class DocumentIR(BaseModel):
    """一份简历的全部文本块，按阅读顺序排列。"""

    model_config = ConfigDict(extra="forbid")

    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    blocks: list[DocumentBlock] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_block_ids(self) -> DocumentIR:
        """block_id 必须唯一，否则填槽回源会对错块。"""
        ids = [b.block_id for b in self.blocks]
        if len(ids) != len(set(ids)):
            raise ValueError("DocumentIR.blocks block_id must be unique")
        return self

    def plain_text(self, separator: str = "\n") -> str:
        """按 order 拼成扁平文本，供 quote 子串匹配。"""
        return separator.join(b.text for b in sorted(self.blocks, key=lambda x: x.order))

    def get_block(self, block_id: str) -> Optional[DocumentBlock]:
        for block in self.blocks:
            if block.block_id == block_id:
                return block
        return None
