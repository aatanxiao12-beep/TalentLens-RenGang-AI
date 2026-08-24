"""简历解析流水线：抽取 → 规则解析 → 归一化 → 可选 LLM 填槽。

对外请用 parse_resume()，不要直接依赖本模块内部类。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.domain.candidate import CandidateProfile, ExtractionWarning
from src.resume.document import DocumentIR
from src.resume.extractor import DocumentExtractor
from src.resume.filler import SemanticFiller, try_create_filler
from src.resume.normalizer import Normalizer
from src.resume.parser import ResumeParser
from src.resume.patch_apply import apply_patches


@dataclass
class ResumeParseResult:
    """一次解析的完整结果。

    profile：映射到数据模型后的用户画像。
    document：原文 IR，填槽回源与后续处理共用，避免再读一遍文件。
    """

    profile: CandidateProfile
    document: DocumentIR


class ResumePipeline:
    """文件 → ResumeParseResult。规则先出草稿；LLM 只填空槽。"""

    def __init__(self, filler: Optional[SemanticFiller] = None) -> None:
        self.extractor = DocumentExtractor()
        self.parser = ResumeParser()
        self.normalizer = Normalizer()
        self.filler = filler

    def process(self, path: str | Path, *, fill: bool = True) -> ResumeParseResult:
        document = self.extractor.extract(path)
        draft = self.parser.parse_draft(document)
        profile = self.normalizer.normalize(draft.profile)
        leftover = list(draft.leftover_blocks)
        resume_text = document.plain_text()

        filled = False
        fill_failed = False
        if fill:
            filler = self.filler if self.filler is not None else try_create_filler()
            if filler is not None:
                for _ in range(2):
                    if not leftover:
                        break
                    patches = filler.propose(resume_text, profile, leftover)
                    if patches.notes == "fallback_empty":
                        fill_failed = True
                    profile, leftover = apply_patches(profile, leftover, patches, resume_text)
                    filled = True
                if fill_failed and leftover:
                    profile.extraction_warnings.append(
                        ExtractionWarning(
                            code="fill_fallback_empty",
                            message="LLM 填槽失败或未消化全部 leftover；剩余写入 unmapped_blocks",
                        )
                    )
            else:
                profile.extraction_warnings.append(
                    ExtractionWarning(
                        code="fill_skipped",
                        message="未配置 LLM，未填槽，unmapped_blocks 未收口",
                    )
                )

        # leftover 在填槽前只是待消化原文，不能提前当成 unmapped
        if filled:
            profile.unmapped_blocks = leftover
        return ResumeParseResult(profile=profile, document=document)


def parse_resume(path: str | Path, *, fill: bool = True) -> ResumeParseResult:
    """简历解析唯一对外接口。

    fill=True 时尝试 LLM 填空槽（未配置 LLM 则只走规则）。
    """
    return ResumePipeline().process(path, fill=fill)
