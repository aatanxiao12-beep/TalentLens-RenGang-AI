"""简历解析包。

对外只使用：
    from src.resume import parse_resume
    result = parse_resume("resume.pdf")
    result.profile   # CandidateProfile
    result.document  # DocumentIR，原文中间表示
"""

from src.resume.exceptions import EmptyDocumentError, UnsupportedDocumentError
from src.resume.pipeline import ResumeParseResult, parse_resume

__all__ = [
    "EmptyDocumentError",
    "ResumeParseResult",
    "UnsupportedDocumentError",
    "parse_resume",
]
