"""文字型 PDF → DocumentIR。不做 OCR。"""

from __future__ import annotations

from pathlib import Path

import pymupdf

from src.resume.document import (
    BlockType,
    DocumentBlock,
    DocumentIR,
    DocumentMetadata,
    SourceFormat,
)
from src.resume.exceptions import EmptyDocumentError, UnsupportedDocumentError


def _is_heading(sizes: list[float], median_size: float) -> bool:
    """字号明显大于全文中位数时，视为标题。"""
    if not sizes:
        return False
    max_size = max(sizes)
    return max_size >= 14 or max_size >= median_size * 1.25


class PDFExtractor:
    """按页抽取文本块，保留阅读顺序和页码。"""

    def extract(self, path: str | Path) -> DocumentIR:
        path = Path(path)
        if path.suffix.lower() != ".pdf":
            raise UnsupportedDocumentError(f"PDFExtractor 只接受 .pdf，收到: {path.suffix}")

        try:
            doc = pymupdf.open(path)
        except Exception as exc:
            raise UnsupportedDocumentError(f"无法打开 PDF: {path.name}") from exc

        try:
            return self._from_doc(doc, filename=path.name)
        finally:
            doc.close()

    def _from_doc(self, doc: pymupdf.Document, filename: str) -> DocumentIR:
        if doc.is_encrypted:
            raise UnsupportedDocumentError(f"加密 PDF 不支持: {filename}")

        all_sizes: list[float] = []
        page_payloads: list[tuple[int, list[dict]]] = []

        for page_index in range(doc.page_count):
            page = doc[page_index]
            raw = page.get_text("dict")
            # type==0 为文本块，type==1 为图片，扫描件往往只有后者
            text_blocks = [b for b in raw.get("blocks", []) if b.get("type") == 0]
            page_payloads.append((page_index + 1, text_blocks))
            for block in text_blocks:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        size = span.get("size")
                        if size:
                            all_sizes.append(float(size))

        median = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0
        blocks: list[DocumentBlock] = []
        order = 0

        for page_no, text_blocks in page_payloads:
            # 只用 PyMuPDF 的块位置排阅读顺序，不把坐标写入 DocumentIR
            text_blocks = sorted(
                text_blocks,
                key=lambda b: (round(b.get("bbox", [0, 0, 0, 0])[1], 1), b.get("bbox", [0, 0, 0, 0])[0]),
            )
            for block in text_blocks:
                lines_text: list[str] = []
                sizes: list[float] = []
                for line in block.get("lines", []):
                    piece = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                    if piece:
                        lines_text.append(piece)
                    for span in line.get("spans", []):
                        if span.get("size"):
                            sizes.append(float(span["size"]))
                text = "\n".join(lines_text).strip()
                if not text:
                    continue

                heading = _is_heading(sizes, median)
                order += 1
                blocks.append(
                    DocumentBlock(
                        block_id=f"block_{order:03d}",
                        text=text,
                        block_type=BlockType.HEADING if heading else BlockType.PARAGRAPH,
                        order=order - 1,
                        page=page_no,
                        heading_level=2 if heading else None,
                    )
                )

        if not blocks:
            raise EmptyDocumentError(f"PDF 无可提取文本（不支持扫描件/OCR）: {filename}")

        return DocumentIR(
            metadata=DocumentMetadata(
                source_format=SourceFormat.PDF,
                filename=filename,
                page_count=doc.page_count,
            ),
            blocks=blocks,
        )
