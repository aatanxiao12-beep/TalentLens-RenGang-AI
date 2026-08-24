"""统一文档抽取入口：仅文字型 .pdf / .docx，不做 OCR。"""

from __future__ import annotations

from pathlib import Path

from src.resume.document import DocumentIR
from src.resume.docx import DOCXExtractor
from src.resume.exceptions import UnsupportedDocumentError
from src.resume.pdf import PDFExtractor

_PDF = PDFExtractor()
_DOCX = DOCXExtractor()


class DocumentExtractor:
    """按后缀分发给 PDF / DOCX 抽取器。"""

    def extract(self, path: str | Path) -> DocumentIR:
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return _PDF.extract(path)
        if suffix == ".docx":
            return _DOCX.extract(path)
        raise UnsupportedDocumentError(
            f"仅支持 .pdf / .docx，不支持 OCR、图片或 .doc: {path.name}"
        )
