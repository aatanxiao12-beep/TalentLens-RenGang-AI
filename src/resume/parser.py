"""DocumentIR → CandidateProfile 草稿。

不追求「能解析各种简历」。不确定则留空，不推断。
稳定抽取：身份、教育、工作、项目、技能。
只用规则，不调用 LLM，不做归一化。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.domain.candidate import (
    BasicInfo,
    CandidateProfile,
    Education,
    Experience,
    ProfileStatus,
    Project,
    ResumeDate,
    Skill,
    UnmappedBlock,
)
from src.resume.document import DocumentBlock, DocumentIR
from src.resume.lexicon import PRESENT_DATES, SKILL_SPLIT
from src.resume.sections import SectionName, looks_like_heading, match_section_title

# 确定性字段：邮箱 / 大陆手机 / 日期区间
# 不用 \w：Python 3 会把「丨」等汉字算进单词，邮箱会被粘上分隔符
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?86[-\s]?)?(1[3-9]\d{9})")
_PRESENT_ALT = "|".join(sorted(PRESENT_DATES, key=lambda s: (-len(s), s)))
DATE_TOKEN = (
    rf"(?:\d{{4}}(?:[./\-年]\d{{1,2}}(?:月)?(?:[./\-]\d{{1,2}}日?)?)?"
    rf"|{_PRESENT_ALT})"
)
DATE_RANGE_RE = re.compile(
    rf"(?P<start>{DATE_TOKEN})\s*[-~—–至到]+\s*(?P<end>{DATE_TOKEN})",
    re.IGNORECASE,
)

DEGREE_RE = re.compile(
    r"(博士|硕士|研究生|学士|本科|专科|高职|Bachelor(?:'s)?|Master(?:'s)?|PhD|MBA)(?:在读)?",
    re.IGNORECASE,
)
MAJOR_RE = re.compile(r"(?:专业|研究方向|方向)[:：]\s*(.+)$")
SCHOOL_RE = re.compile(r"([\u4e00-\u9fffA-Za-z0-9]+(?:大学|学院|University|College))")
COMPANY_RE = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9]+(?:公司|集团|科技|银行|有限|研究所|中心))"
)
POSITION_RE = re.compile(
    r"((?:Java|JAVA|后端|服务端|高级|资深|实习)?[\u4e00-\u9fffA-Za-z]*"
    r"(?:工程师|开发|架构师|经理|专员|总监|负责人|实习生|Engineer|Developer|Intern))",
    re.IGNORECASE,
)
NAME_LABEL_RE = re.compile(r"(?:姓名|Name)[:：]\s*([^\s|，,]+)")
LOCATION_RE = re.compile(r"(?:现居|地点|地址|Location)[:：]\s*([^\s|，,]+)")
# 允许「李 明」这种排版空格；取值时不在这里折叠
CJK_NAME_RE = re.compile(r"^[\u4e00-\u9fff](?:\s*[\u4e00-\u9fff]){1,3}$")  # CJK：中日韩汉字姓名
_NOT_NAME = {
    "应届生",
    "本科生",
    "研究生",
    "硕士生",
    "博士生",
    "共产党员",
    "共青团员",
    "预备党员",
}
_LABELED_HEADING = re.compile(r"^([\u4e00-\u9fffA-Za-z]{2,12})[:：]")
_EXPLICIT_SKILL_LIST = re.compile(r"如\s*(.+?)等")
# 项目/工作/教育正文中会出现「技术栈：」等行内标签，不能当作新章节切开
_INLINE_SECTION_PARENTS = frozenset(
    {SectionName.EDUCATION, SectionName.EXPERIENCE, SectionName.PROJECTS}
)
# 同条「标签：正文」只允许切出技能，避免「荣誉奖项：…」把后面教育切走
_INLINE_SECTION_SWITCH = {SectionName.SKILLS, SectionName.SUMMARY, SectionName.LANGUAGE}
RANKING_RE = re.compile(r"[（(][^）)]*(?:双一流|211|985)[^）)]*[）)]")
RANKING_TOKEN_RE = re.compile(r"^[（(][^）)]*(?:双一流|211|985)[^）)]*[）)]$")
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
DEMO_RE = re.compile(r"(?:在线\s*)?(?:Demo|演示|仓库地址)[:：]\s*\S+", re.IGNORECASE)
COURSEWORK_LABEL_RE = re.compile(r"主修课程[:：]\s*(.+)", re.DOTALL)
_GITHUB_RE = re.compile(r"github\.com/\S+", re.IGNORECASE)
TECH_STACK_RE = re.compile(r"技术栈[:：]\s*(.+)")
SKILL_LINE_SPLIT = re.compile(r"[\n◼•]+")
SKILL_PROSE_RE = re.compile(r"^(熟悉|了解|掌握|具备|善于|熟练)")
_SKIP_MAJOR = {"在读", "应届", "统招", "-", "—"}

# 会写入结构化字段的章节；其余先进 leftover，填槽后再决定 unmapped
_PROFILE_SECTIONS = {
    SectionName.EDUCATION,
    SectionName.EXPERIENCE,
    SectionName.PROJECTS,
    SectionName.SKILLS,
    SectionName.SUMMARY,  # 规则已写入 profile.summary，不再进 leftover
}


@dataclass
class _Section:
    """切出来的一个章节及其正文块。"""

    name: SectionName
    blocks: list[DocumentBlock]


@dataclass
class ProfileDraft:
    """规则解析草稿。leftover 尚未成为 unmapped_blocks。"""

    profile: CandidateProfile
    leftover_blocks: list[UnmappedBlock] = field(default_factory=list)  # leftover：尚未入槽的原文


def _date(raw: str) -> ResumeDate:
    """只留原文；year/month/is_present 由 Normalizer 解析。"""
    return ResumeDate(raw=raw.strip())


def _split_inline_heading(block: DocumentBlock) -> tuple[SectionName | None, DocumentBlock | None]:
    """首行是章节标题、后文是正文时切开。整块标题则只返回章节名。"""
    lines = [ln.strip() for ln in block.text.splitlines() if ln.strip()]
    if not lines:
        return None, None
    title = match_section_title(lines[0])
    rest_lines = lines[1:]
    if title is None:
        labeled = _LABELED_HEADING.match(lines[0])
        if labeled:
            title = match_section_title(labeled.group(1))
            if title not in _INLINE_SECTION_SWITCH:
                title = None
            elif title is not None:
                after = lines[0][labeled.end() :].strip()
                rest_lines = ([after] if after else []) + lines[1:]
    if title is None:
        return None, None
    if not rest_lines:
        return title, None
    rest = block.model_copy(update={"text": "\n".join(rest_lines)})
    return title, rest


def detect_sections(doc: DocumentIR) -> list[_Section]:
    """按标题切章节；标题之前的内容归入个人信息。"""
    ordered = sorted(doc.blocks, key=lambda b: b.order)
    sections: list[_Section] = [_Section(SectionName.PERSONAL, [])]
    current = sections[0]

    for block in ordered:
        title = match_section_title(block.text) if looks_like_heading(block) or match_section_title(block.text) else None
        rest: DocumentBlock | None = None
        if title is None:
            title, rest = _split_inline_heading(block)
            # 项目条目的「技术栈：」不能触发技能章节，否则后续项目会被拆走
            if title is not None and current.name in _INLINE_SECTION_PARENTS:
                title, rest = None, None
        if title:
            current = _Section(title, [])
            sections.append(current)
            if rest is not None:
                current.blocks.append(rest)
            continue
        current.blocks.append(block)

    return [s for s in sections if s.blocks or s.name == SectionName.PERSONAL]


def _looks_like_new_entry_start(gap: str) -> bool:
    """两段日期之间的缝隙像新一条学校/公司/项目，而非描述里的第二个日期。"""
    text = gap.strip()
    if not text:
        return True
    if text.startswith("◼") or text.startswith("•"):
        return False
    head = text[:48]
    if SCHOOL_RE.search(head) or COMPANY_RE.search(head):
        return True
    # 叙述句里的第二个日期（「一期…二期…」）不拆
    prose_markers = ("负责", "实现", "完成", "参与", "期间", "阶段", "二期", "一期")
    if any(text.startswith(marker) for marker in prose_markers):
        return False
    if "。" in text or "；" in text:
        return False
    return len(text) <= 40


def _expand_blocks_by_date_ranges(block: DocumentBlock) -> list[DocumentBlock]:
    """DOCX 常把多段教育/经历压成一段；仅在缝隙像新条目时按日期切开。"""
    text = re.sub(r"\s+", " ", block.text.strip())
    if not text:
        return [block]
    matches = list(DATE_RANGE_RE.finditer(text))
    if len(matches) <= 1:
        return [block]

    split_at = [0]
    for index in range(1, len(matches)):
        gap = text[matches[index - 1].end() : matches[index].start()]
        if _looks_like_new_entry_start(gap):
            split_at.append(index)
    if len(split_at) == 1:
        return [block]

    pieces: list[str] = []
    for pos, start_index in enumerate(split_at):
        end_index = (
            split_at[pos + 1] if pos + 1 < len(split_at) else len(matches)
        ) - 1
        piece_start = 0 if start_index == 0 else matches[start_index - 1].end()
        piece_end = matches[end_index].end()
        piece = text[piece_start:piece_end].strip()
        if piece:
            pieces.append(piece)
    tail = text[matches[-1].end() :].strip()
    if tail and pieces:
        pieces[-1] = f"{pieces[-1]} {tail}".strip()
    if not pieces:
        return [block]
    return [
        block.model_copy(update={"text": piece, "block_id": f"{block.block_id}#{index}"})
        for index, piece in enumerate(pieces)
    ]


def _split_entries(blocks: list[DocumentBlock]) -> list[list[DocumentBlock]]:
    """遇到新的日期区间则开启下一条经历/教育/项目（含单块内多段）。"""
    entries: list[list[DocumentBlock]] = []
    current: list[DocumentBlock] = []
    for block in blocks:
        for piece in _expand_blocks_by_date_ranges(block):
            if DATE_RANGE_RE.search(piece.text) and current:
                entries.append(current)
                current = [piece]
            else:
                current.append(piece)
    if current:
        entries.append(current)
    return entries


def _table_pairs(blocks: list[DocumentBlock]) -> dict[str, tuple[str, DocumentBlock]]:
    """把「学校 | XX大学」这类表格行收成标签→值。"""
    pairs: dict[str, tuple[str, DocumentBlock]] = {}
    for block in blocks:
        if " | " not in block.text:
            continue
        left, right = [p.strip() for p in block.text.split(" | ", 1)]
        if left and right:
            pairs[left] = (right, block)
    return pairs


def _wide_columns(text: str) -> list[str]:
    """按连续空白切开多列表格式（学校 / 专业 / 学历 / 日期）。"""
    parts = [p.strip() for p in re.split(r"\s{2,}", text) if p.strip()]
    return parts if len(parts) >= 2 else []


def _looks_like_major(token: str) -> bool:
    """排除院校档次、在读等，避免把「(双一流)」当成专业。"""
    token = token.strip()
    if not token or token in _SKIP_MAJOR or RANKING_TOKEN_RE.fullmatch(token):
        return False
    if DATE_RANGE_RE.search(token) or DEGREE_RE.fullmatch(token) or SCHOOL_RE.fullmatch(token):
        return False
    return True


def _pick_major(text: str, header: DocumentBlock) -> str | None:
    """多列优先，避免「研究方向：…」吃到后面的学历和日期。"""
    cols = _wide_columns(text)
    if cols:
        for col in cols:
            labeled = MAJOR_RE.search(col)
            if labeled:
                value = labeled.group(1).strip()
                if value:
                    return value
            if _looks_like_major(col) and not RANKING_RE.search(col):
                return col
        return None
    labeled = MAJOR_RE.search(text)
    if labeled:
        value = labeled.group(1).strip()
        if value and _looks_like_major(value):
            return value
    return None


def _extract_education(blocks: list[DocumentBlock]) -> tuple[list[Education], list[UnmappedBlock]]:
    """优先吃表格键值对；否则按日期切条再用正则抽学校/学历/专业。"""
    coursework_blocks: list[DocumentBlock] = []
    body_blocks: list[DocumentBlock] = []
    for block in blocks:
        if COURSEWORK_LABEL_RE.search(block.text) and not DATE_RANGE_RE.search(block.text):
            coursework_blocks.append(block)
        else:
            body_blocks.append(block)

    pairs = _table_pairs(body_blocks)
    if pairs and any(k in pairs for k in ("学校", "院校", "大学")):
        school_key = next((k for k in ("学校", "院校", "大学") if k in pairs), None)
        school, sb = pairs[school_key] if school_key else (None, body_blocks[0])
        major, mb = pairs.get("专业", (None, sb))
        degree, db = pairs.get("学历", pairs.get("学位", (None, sb)))
        edu = Education()
        if school:
            edu.institution = school
        if major:
            edu.major = major
        if degree:
            edu.degree = degree
        unused = [
            UnmappedBlock(
                block_id=b.block_id,
                text=b.text.strip(),
                section=SectionName.EDUCATION.value,
                reason="field_not_in_schema",
            )
            for b in blocks
            if b.text.strip() and b is not sb and b is not mb and b is not db
        ]
        return [edu], unused

    result: list[Education] = []
    unused: list[UnmappedBlock] = []
    for entry in _split_entries(body_blocks):
        header = entry[0]
        text = " ".join(b.text for b in entry)
        rng = DATE_RANGE_RE.search(header.text) or DATE_RANGE_RE.search(text)
        edu = Education()
        if rng:
            edu.start = _date(rng.group("start"))
            edu.end = _date(rng.group("end"))
        school = SCHOOL_RE.search(text)
        if school:
            edu.institution = school.group(1)
        degree = DEGREE_RE.search(text)
        if degree:
            edu.degree = degree.group(1)
        edu.major = _pick_major(header.text, header) or _pick_major(text, header)
        if edu.major is None and school:
            leftover = RANKING_RE.sub(" ", text)
            leftover = leftover.replace(school.group(1), " ")
            if rng:
                leftover = leftover.replace(rng.group(0), " ")
            if degree:
                leftover = leftover.replace(degree.group(1), " ")
            leftover = leftover.replace("|", " ")
            tokens = [t for t in leftover.split() if t and t not in {"-", "—"} and _looks_like_major(t)]
            if tokens:
                edu.major = tokens[0]
        if edu.institution or edu.degree or edu.start:
            result.append(edu)
            for extra in entry[1:]:
                extra_text = extra.text.strip()
                if extra_text:
                    unused.append(
                        UnmappedBlock(
                            block_id=extra.block_id,
                            text=extra_text,
                            section=SectionName.EDUCATION.value,
                            reason="field_not_in_schema",
                        )
                    )
    if result and coursework_blocks:
        target = result[0]
        for block in coursework_blocks:
            match = COURSEWORK_LABEL_RE.search(block.text)
            if not match:
                continue
            for part in SKILL_SPLIT.split(match.group(1)):
                name = part.strip()
                if name:
                    target.coursework.append(name)
    return result, unused


def _header_rest(block: DocumentBlock) -> str:
    """去掉日期区间后的标题残留，用来找公司/职位/项目名。"""
    text = DATE_RANGE_RE.sub("", block.text)
    return re.sub(r"\s+", " ", text).strip(" |-—")


def _clean_project_name(name: str) -> str:
    """去掉 Demo/URL，不改项目标题本身。"""
    cleaned = DEMO_RE.sub("", name)
    cleaned = URL_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" |-—")


def _extract_experience(blocks: list[DocumentBlock]) -> list[Experience]:
    """按日期切多段工作，抽公司/职位/描述，原文不改写。"""
    result: list[Experience] = []
    for entry in _split_entries(blocks):
        header = entry[0]
        rng = DATE_RANGE_RE.search(header.text)
        exp = Experience()
        if rng:
            exp.start = _date(rng.group("start"))
            exp.end = _date(rng.group("end"))
        rest = _header_rest(header)
        company = COMPANY_RE.search(rest) or COMPANY_RE.search(header.text)
        if company:
            exp.company = company.group(1)
        position = POSITION_RE.search(rest)
        if not position and len(entry) > 1:
            position = POSITION_RE.search(entry[1].text)
            if position:
                exp.position = position.group(1)
        elif position:
            exp.position = position.group(1)
        desc_blocks = [b for b in entry[1:] if b.text.strip()]
        if desc_blocks:
            desc = " ".join(b.text.strip() for b in desc_blocks)
            exp.description = desc
        if exp.company or exp.position or exp.start:
            result.append(exp)
    return result


def _extract_projects(blocks: list[DocumentBlock]) -> list[Project]:
    """按日期切项目；标题去掉日期和角色后当作项目名。"""
    result: list[Project] = []
    for entry in _split_entries(blocks):
        header = entry[0]
        rng = DATE_RANGE_RE.search(header.text)
        project = Project()
        if rng:
            project.start = _date(rng.group("start"))
            project.end = _date(rng.group("end"))
        rest = _header_rest(header)
        role = POSITION_RE.search(rest)
        name = rest
        if role:
            project.role = role.group(1)
            name = rest.replace(role.group(1), "").strip(" |-")
        name = _clean_project_name(name)
        if name:
            project.name = name
        desc_blocks = entry[1:]
        if desc_blocks:
            desc = " ".join(b.text.strip() for b in desc_blocks if b.text.strip())
            if desc:
                project.description = desc
        for extra in desc_blocks:
            gh = _GITHUB_RE.search(extra.text)
            if gh and not project.url:
                project.url = gh.group(0)
                break
        if project.name or project.start:
            result.append(project)
    return result


def _add_skill(skills: list[Skill], seen: set[str], name: str, _block: DocumentBlock) -> None:
    name = name.strip().strip("◼•·- ")
    if not name or match_section_title(name) or len(name) > 40:
        return
    key = name.lower()
    if key in seen:
        return
    seen.add(key)
    skills.append(Skill(name=name))


def _extract_skills(blocks: list[DocumentBlock]) -> list[Skill]:
    """只收明确列表：技术栈：… 或顿号/逗号分隔。分类标题和长句不推断成技能。"""
    skills: list[Skill] = []
    seen: set[str] = set()
    for block in blocks:
        for line in SKILL_LINE_SPLIT.split(block.text):
            line = line.strip()
            if not line:
                continue
            stack = TECH_STACK_RE.search(line)
            if stack:
                for part in SKILL_SPLIT.split(stack.group(1)):
                    _add_skill(skills, seen, part, block)
                continue
            explicit = _EXPLICIT_SKILL_LIST.search(line)
            if explicit:
                for part in SKILL_SPLIT.split(explicit.group(1)):
                    _add_skill(skills, seen, part, block)
                continue
            # 「Java后端开发：熟悉…」是分类+陈述，不是技能列表
            if "：" in line or ":" in line:
                continue
            if SKILL_PROSE_RE.search(line) or "。" in line:
                continue
            for part in SKILL_SPLIT.split(line):
                _add_skill(skills, seen, part, block)
    return skills


def _collect_tech_stack(blocks: list[DocumentBlock], existing: list[Skill]) -> list[Skill]:
    """项目里的「技术栈：」是显式技能列表，并入 skills，不做能力映射。"""
    seen = {s.name.lower() for s in existing}
    extra: list[Skill] = []
    for block in blocks:
        match = TECH_STACK_RE.search(block.text)
        if not match:
            continue
        for part in SKILL_SPLIT.split(match.group(1)):
            _add_skill(extra, seen, part, block)
    return existing + extra


def _extract_basic(blocks: list[DocumentBlock]) -> BasicInfo:
    """从文首/个人信息区抽姓名、邮箱、电话、城市。"""
    info = BasicInfo()
    for block in blocks:
        text = block.text
        if info.email is None:
            email = EMAIL_RE.search(text)
            if email:
                info.email = email.group(0)
        if info.phone is None:
            phone = PHONE_RE.search(text)
            if phone:
                info.phone = phone.group(1)
        if info.name is None:
            labeled = NAME_LABEL_RE.search(text)
            if labeled:
                info.name = labeled.group(1)
            elif CJK_NAME_RE.match(text.strip()) and "".join(text.split()) not in _NOT_NAME:
                info.name = text.strip()
        if info.location is None:
            loc = LOCATION_RE.search(text)
            if loc:
                info.location = loc.group(1)
            else:
                for token in re.split(r"[|｜,，\s]+", text):
                    if token.endswith("市") or token in {"杭州", "北京", "上海", "深圳", "广州", "成都"}:
                        info.location = token
                        break
    return info


def _extract_summary(blocks: list[DocumentBlock]) -> str | None:
    """自我评价 / 个人总结：整块并入 summary，不丢原文。"""
    parts = [block.text.strip() for block in blocks if block.text.strip()]
    if not parts:
        return None
    return "\n".join(parts)


def _collect_unmapped(sections: list[_Section]) -> list[UnmappedBlock]:
    """证书 / 获奖等：识别得到但不进 Schema，原文整块留下。SUMMARY 已写入 profile.summary。"""
    mapped = _PROFILE_SECTIONS | {SectionName.PERSONAL}
    result: list[UnmappedBlock] = []
    for section in sections:
        if section.name in mapped:
            continue
        for block in section.blocks:
            text = block.text.strip()
            if not text:
                continue
            result.append(
                UnmappedBlock(
                    block_id=block.block_id,
                    text=text,
                    section=section.name.value,
                    reason="section_not_in_schema",
                )
            )
    return result


class ResumeParser:
    """规则解析器：章节 → 条目 → 字段。"""

    def parse_draft(self, document: DocumentIR) -> ProfileDraft:
        """结构化字段入画像；对不上的原文先放 leftover，不写 unmapped_blocks。"""
        sections = detect_sections(document)
        by_name = {s.name: s.blocks for s in sections}

        basic = _extract_basic(by_name.get(SectionName.PERSONAL, []))
        education, edu_unused = _extract_education(by_name.get(SectionName.EDUCATION, []))
        experience = _extract_experience(by_name.get(SectionName.EXPERIENCE, []))
        projects = _extract_projects(by_name.get(SectionName.PROJECTS, []))
        skills = _extract_skills(by_name.get(SectionName.SKILLS, []))
        skills = _collect_tech_stack(document.blocks, skills)
        summary = _extract_summary(by_name.get(SectionName.SUMMARY, []))

        # current_title 只来自工作经历，不把页眉「JAVA后端应用开发」这类方向词当成职位或求职意向
        if experience and experience[0].position and basic.current_title is None:
            basic.current_title = experience[0].position

        leftover = _collect_unmapped(sections) + edu_unused
        profile = CandidateProfile(
            status=ProfileStatus.DRAFT,
            basic_info=basic,
            summary=summary,
            education=education,
            experience=experience,
            projects=projects,
            skills=skills,
        )
        return ProfileDraft(profile=profile, leftover_blocks=leftover)

    def parse(self, document: DocumentIR) -> CandidateProfile:
        """只返回草稿画像。unmapped_blocks 仍为空，等填槽后再收口。"""
        return self.parse_draft(document).profile
