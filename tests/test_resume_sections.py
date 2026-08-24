"""简历章节切分：项目内「技术栈」不应拆走后续条目。"""

from __future__ import annotations

from src.resume.document import BlockType, DocumentBlock, DocumentIR, SourceFormat
from src.resume.parser import ResumeParser, detect_sections
from src.resume.sections import SectionName


def _block(block_id: str, text: str, order: int) -> DocumentBlock:
    return DocumentBlock(
        block_id=block_id,
        text=text,
        order=order,
        block_type=BlockType.PARAGRAPH,
        page=1,
    )


def test_projects_not_split_by_inline_tech_stack() -> None:
    """项目条目的「技术栈：」行不能触发技能章节，否则第二个项目会丢失。"""
    blocks = [
        _block("h", "项目经历", 0),
        _block("p1", "餐饮点餐系统 2025.12-2026.01-独立开发", 1),
        _block("p2", "技术栈：Java · Spring Boot · MySQL", 2),
        _block("p3", "实现用户点餐与订单管理。", 3),
        _block("p4", "GIS AI 助手 2026.05-至今-独立开发", 4),
        _block("p5", "技术栈：Python · FastAPI", 5),
        _block("p6", "RAG 问答与 Agent 编排。", 6),
        _block("s", "专业技能", 7),
        _block("s1", "Java、Spring Boot", 8),
        _block("sum", "自我评价", 9),
        _block("sum1", "自我驱动，善于学习。", 10),
    ]
    doc = DocumentIR(
        blocks=blocks,
        metadata={"source_format": SourceFormat.TXT, "filename": "t.txt"},
    )
    sections = detect_sections(doc)
    by_name = {section.name: section.blocks for section in sections}
    assert len(by_name[SectionName.PROJECTS]) == 6

    draft = ResumeParser().parse_draft(doc)
    assert len(draft.profile.projects) == 2
    assert "GIS" in (draft.profile.projects[1].name or "")
    assert draft.profile.projects[0].description
    assert "自我驱动" in (draft.profile.summary or "")


def test_education_splits_merged_docx_line() -> None:
    """DOCX 常把多所学校写在同一段，须按日期区间切开。"""
    merged = (
        "湘潭大学(双一流)                                  测绘工程                        本科                   "
        "2021.09--2025.07福州大学(211、双一流)                 研究方向：地理信息与计算机交叉           硕士在读                  "
        "2025.09--2028.07"
    )
    blocks = [
        _block("e1", merged, 0),
        _block("e2", "主修课程：Java程序设计、数据结构与算法", 1),
    ]
    doc = DocumentIR(
        blocks=[_block("h", "教育背景", 0), *blocks],
        metadata={"source_format": SourceFormat.TXT, "filename": "t.txt"},
    )
    draft = ResumeParser().parse_draft(doc)
    assert len(draft.profile.education) == 2
    assert draft.profile.education[0].institution == "湘潭大学"
    assert draft.profile.education[0].major == "测绘工程"
    assert draft.profile.education[1].institution == "福州大学"
    assert "地理信息" in (draft.profile.education[1].major or "")
    assert any("Java" in c for c in draft.profile.education[0].coursework)


def test_summary_not_in_leftover() -> None:
    """自我评价已写入 summary，不应再进 leftover 重复送 LLM。"""
    doc = DocumentIR(
        blocks=[
            _block("h", "自我评价", 0),
            _block("s1", "自我驱动，善于学习。", 1),
        ],
        metadata={"source_format": SourceFormat.TXT, "filename": "t.txt"},
    )
    draft = ResumeParser().parse_draft(doc)
    assert "自我驱动" in (draft.profile.summary or "")
    assert not any("自我驱动" in b.text for b in draft.leftover_blocks)


def test_experience_not_false_split_by_second_date() -> None:
    """经历描述里的第二个日期不应把一条经历拆成两条。"""
    merged = (
        "某科技公司 Java 开发 2022.01--2023.06 "
        "负责一期系统建设，二期迁移于 2023.03--2023.06 完成上线。"
    )
    doc = DocumentIR(
        blocks=[_block("h", "工作经历", 0), _block("e1", merged, 1)],
        metadata={"source_format": SourceFormat.TXT, "filename": "t.txt"},
    )
    draft = ResumeParser().parse_draft(doc)
    assert len(draft.profile.experience) == 1


def test_unmapped_redacted_for_match_slim() -> None:
    from src.domain.candidate import BasicInfo, CandidateProfile, UnmappedBlock
    from src.job.matcher import _slim_candidate
    from src.resume.redact import PLACEHOLDER

    profile = CandidateProfile(
        basic_info=BasicInfo(name="谭彪", phone="13800138000"),
        unmapped_blocks=[
            UnmappedBlock(
                block_id="u1",
                text="谭彪的补充经历 13800138000",
                section="campus",
                reason="section_not_in_schema",
            )
        ],
    )
    slim = _slim_candidate(profile.model_dump(mode="json"))
    text = slim["unmapped_blocks"][0]["text"]
    assert PLACEHOLDER in text
    assert "13800138000" not in text
    assert "谭彪" not in text
