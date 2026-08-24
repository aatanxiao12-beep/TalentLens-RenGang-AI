"""简历解析：规则通路不依赖 LLM。"""

from __future__ import annotations

from pathlib import Path

from docx import Document

from src.resume import parse_resume
from src.resume.exceptions import UnsupportedDocumentError


def _write_sample_docx(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("姓名：张三")
    doc.add_paragraph("邮箱：zhangsan@example.com")
    doc.add_paragraph("现居：杭州")
    doc.add_paragraph("教育经历")
    doc.add_paragraph("某某大学 本科 计算机科学与技术 2020.09-2024.06")
    doc.add_paragraph("工作经历")
    doc.add_paragraph("某某科技公司 Java工程师 2024.07-至今")
    doc.add_paragraph("专业技能")
    doc.add_paragraph("Java、Spring、Kubernetes")
    doc.save(path)
    return path


def test_parse_resume_rules_only_reads_docx(tmp_path: Path) -> None:
    path = _write_sample_docx(tmp_path / "resume.docx")
    result = parse_resume(path, fill=False)
    profile = result.profile
    assert result.document.plain_text()
    assert profile.basic_info.email == "zhangsan@example.com"
    names = {skill.name.lower() for skill in profile.skills}
    assert any("java" in name or "kubernetes" in name for name in names) or profile.experience


def test_parse_resume_rejects_unsupported_suffix(tmp_path: Path) -> None:
    path = tmp_path / "resume.txt"
    path.write_text("姓名：张三", encoding="utf-8")
    try:
        parse_resume(path, fill=False)
    except UnsupportedDocumentError:
        return
    raise AssertionError("应拒绝非 pdf/docx")
