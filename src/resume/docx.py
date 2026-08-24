"""DOCX → DocumentIR。处理段落、标题、排版表格，以及文本框。"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from src.resume.document import (
    BlockType,
    DocumentBlock,
    DocumentIR,
    DocumentMetadata,
    SourceFormat,
)
from src.resume.exceptions import EmptyDocumentError, UnsupportedDocumentError

_W_P = qn("w:p")
_W_TBL = qn("w:tbl")
_W_TXBX = qn("w:txbxContent")
_MC_AC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"
_MC_CHOICE = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Choice"
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def _iter_flow(parent, document: Document):
    """按文档序产出段落和表格。

    文本框（w:txbxContent）内的段落一并产出。
    AlternateContent 只走 Choice，避免 DrawingML / VML 各抽一遍。
    不深入表格单元格，避免和表格行抽取重复。
    """
    for child in parent.iterchildren():
        tag = child.tag
        if not isinstance(tag, str):
            continue
        if tag == _MC_AC:
            branch = child.find(_MC_CHOICE)
            if branch is None:
                branch = child.find(_MC_FALLBACK)
            if branch is not None:
                yield from _iter_flow(branch, document)
            continue
        if tag == _W_TXBX:
            yield from _iter_flow(child, document)
            continue
        if tag == _W_P:
            yield Paragraph(child, document)
            yield from _iter_flow(child, document)
            continue
        if tag == _W_TBL:
            yield Table(child, document)
            continue
        yield from _iter_flow(child, document)


def _heading_level(style_name: str) -> int | None:
    """从 Word 样式名解析标题级别（Heading 1 / 标题 1）。"""
    name = style_name.lower()
    for n in range(1, 7):
        if f"heading {n}" in name or f"标题 {n}" in name:
            return n
    if "title" in name or name == "标题":
        return 1
    return None


class DOCXExtractor:
    """抽取 DOCX。表格行压成「左 | 右」；文本框按文档序展开。"""

    def extract(self, path: str | Path) -> DocumentIR:
        path = Path(path)
        if path.suffix.lower() != ".docx":
            raise UnsupportedDocumentError(f"DOCXExtractor 只接受 .docx，收到: {path.suffix}")

        try:
            document = Document(str(path))
        except Exception as exc:
            raise UnsupportedDocumentError(f"无法打开 DOCX: {path.name}") from exc

        blocks: list[DocumentBlock] = []
        order = 0

        for item in _iter_flow(document.element.body, document):
            if isinstance(item, Paragraph):
                text = (item.text or "").strip()
                if not text:
                    continue
                style_name = (item.style.name or "") if item.style is not None else ""
                level = _heading_level(style_name)
                is_list = "list" in style_name.lower() or "列表" in style_name
                if level:
                    block_type = BlockType.HEADING
                elif is_list:
                    block_type = BlockType.LIST_ITEM
                else:
                    block_type = BlockType.PARAGRAPH
                order += 1
                blocks.append(
                    DocumentBlock(
                        block_id=f"block_{order:03d}",
                        text=text,
                        block_type=block_type,
                        order=order - 1,
                        page=1,
                        style=style_name or None,
                        heading_level=level,
                    )
                )
            else:
                for row in item.rows:
                    cells = [" ".join(cell.text.split()) for cell in row.cells]
                    cells = [c for c in cells if c]
                    if not cells:
                        continue
                    # 合并单元格会重复同一文本，相邻去重：A | A | B → A | B
                    deduped: list[str] = []
                    for cell in cells:
                        if not deduped or deduped[-1] != cell:
                            deduped.append(cell)
                    text = " | ".join(deduped)
                    order += 1
                    blocks.append(
                        DocumentBlock(
                            block_id=f"block_{order:03d}",
                            text=text,
                            block_type=BlockType.TABLE_CELL,
                            order=order - 1,
                            page=1,
                            style="Table",
                        )
                    )

        if not blocks:
            raise EmptyDocumentError(f"DOCX 无可提取文本: {path.name}")

        return DocumentIR(
            metadata=DocumentMetadata(
                source_format=SourceFormat.DOCX,
                filename=path.name,
                page_count=1,
            ),
            blocks=blocks,
        )
