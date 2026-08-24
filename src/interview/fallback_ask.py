"""出题失败后的填槽降级。

主路径仍走 ask 模型。仅当 propose_question 两次调用都失败时，按 intent 填槽拼出一题。
面向新一代信息技术岗位（算法 / 工程 / 产品等），用当前焦点与 probe 填槽，不预生成整场题库。
评测不做题库降级。
"""

from __future__ import annotations

from enum import Enum

from src.domain.interview import InterviewIntent, InterviewSession
from src.domain.job import RoleFamily
from src.domain.match import InterviewTask
from src.interview.context import asked_questions, is_duplicate_question, last_qa
from src.interview.schemas import AskProposal
from src.utils.logger import get_logger

logger = get_logger("interview.fallback")

# 题干撞车时追加，改变原文归一化结果
_DEDUP_SUFFIX = "请换一次和已问过不同的实际例子。"


class RoleLens(str, Enum):
    """降级问法口吻。按岗位族收成三类，避免为每个 title 维护题库。"""

    ENGINEERING = "engineering"  # 后端 / 前端 / 运维 / 算法工程
    ALGORITHM = "algorithm"  # 人工智能算法 / 科研 / 数据
    PRODUCT = "product"  # 产品 / 设计


def fallback_propose_question(session: InterviewSession) -> AskProposal:
    """按 intent 填槽出题。只在模型出题失败后调用。"""
    if session.active_scenario is not None and (
        session.current_focus_name or ""
    ).strip() == "情景综合":
        scen = session.active_scenario
        title = (scen.title or scen.chunk_id or "该故障").strip()
        hints = [h.strip() for h in scen.expected_point_hints if h and str(h).strip()]
        if len(hints) < 2:
            hints = (hints + ["排查步骤", "关键校验点", "如何确认修复"])[:3]
        else:
            hints = hints[:3]
        question = f"线上出现「{title}」这类情况时，你会先核对哪几件事？"
        return AskProposal(question=question, expected_points=hints)

    intent = session.intent or InterviewIntent.OPEN
    lens = role_lens(session)
    focus = _focus_label(session)
    probe = _probe_for_focus(session)
    uncovered = _uncovered_point(session)
    asked = asked_questions(session)

    for question in _question_candidates(intent, lens, focus, probe, uncovered):
        if not is_duplicate_question(question, asked):
            points = _expected_points(intent, lens, probe, uncovered)
            logger.info(
                "ask fallback intent=%s lens=%s focus=%s",
                intent.value,
                lens.value,
                focus,
            )
            return AskProposal(question=question, expected_points=points)

    # 模板全撞车：加一句换例子，保证能落盘
    base = _question_candidates(intent, lens, focus, probe, uncovered)[0]
    question = f"{base.rstrip('？?')}。{_DEDUP_SUFFIX}"
    logger.info("ask fallback dedup-suffix intent=%s focus=%s", intent.value, focus)
    return AskProposal(
        question=question,
        expected_points=_expected_points(intent, lens, probe, uncovered),
    )


def role_lens(session: InterviewSession) -> RoleLens:
    """岗位族 → 降级口吻。other 默认按工程落地核实。"""
    family = session.job.role_family
    if family in {RoleFamily.PRODUCT, RoleFamily.DESIGN}:
        return RoleLens.PRODUCT
    if family in {
        RoleFamily.ALGORITHM,
        RoleFamily.DATA_SCIENCE,
        RoleFamily.RESEARCH,
        RoleFamily.DATA,
    }:
        return RoleLens.ALGORITHM
    return RoleLens.ENGINEERING


def _focus_label(session: InterviewSession) -> str:
    name = (session.current_focus_name or "").strip()
    if name:
        return name
    title = (session.job.title or "").strip()
    return title or "本岗位核心工作"


def _current_task(session: InterviewSession) -> InterviewTask | None:
    key = (session.current_focus_name or "").strip().lower()
    if not key:
        return None
    for task in session.match.interview_tasks:
        if (task.name or "").strip().lower() == key:
            return task
    return None


def _optional_text(value: str | None) -> str:
    return (value or "").strip()


def _probe_for_focus(session: InterviewSession) -> str:
    """当前焦点对应的 probe；任务没有则看 to_verify。"""
    task = _current_task(session)
    probe = _optional_text(task.probe if task else None)
    if probe:
        return probe
    key = (session.current_focus_name or "").strip().lower()
    for item in session.match.to_verify:
        if (item.name or "").strip().lower() != key:
            continue
        probe = _optional_text(item.probe)
        if probe:
            return probe
    return ""


def _uncovered_point(session: InterviewSession) -> str:
    """上一题 expected_points 里，回答原文未点到的第一条。供 follow_up 填槽。"""
    qa = last_qa(session)
    if not qa.expected_points or not qa.answer:
        return ""
    blob = "".join(qa.answer.split())
    for point in qa.expected_points:
        token = "".join(point.split())
        if token and token not in blob:
            return point.strip()
    return qa.expected_points[0].strip()


def _clip_point(text: str, fallback: str) -> str:
    """压进 expected_points 的 2–40 字限制。"""
    value = "".join((text or "").split())
    if len(value) < 2:
        value = fallback
    return value[:40]


def _question_candidates(
    intent: InterviewIntent,
    lens: RoleLens,
    focus: str,
    probe: str,
    uncovered: str,
) -> list[str]:
    """同一 intent 多条变体，避开已问题原文。"""
    topic = f"{focus}的{probe}" if probe else focus
    gap = uncovered or "还没讲清的落地细节"

    if intent is InterviewIntent.FOLLOW_UP:
        return [
            f"刚才「{gap}」还没讲清。结合「{focus}」，你当时具体怎么处理的？怎么验证结果？",
            f"顺着上一答往下：就「{gap}」，你在「{focus}」里亲手做的步骤和观测是什么？",
            f"「{gap}」这一点再展开一次，不要复述概念，讲一次真实处理过程。",
        ]
    if intent is InterviewIntent.WRAP_UP:
        return [
            f"最后补一口：和「{focus}」相关、本场还没展开的一次实际操作，你怎么做、怎么验收、踩过什么坑？",
            f"收个尾：若只能再核实「{topic}」一件事，你最想补充哪次真实项目里的做法和结果？",
        ]
    if intent is InterviewIntent.SWITCH:
        stems = _open_stems(lens, focus, topic, switching=True)
        return stems
    return _open_stems(lens, focus, topic, switching=False)


def _open_stems(lens: RoleLens, focus: str, topic: str, *, switching: bool) -> list[str]:
    """open / switch 共用信息技术岗核实句式；switch 标明换方向。"""
    lead = f"接下来看「{focus}」。" if switching else ""
    if lens is RoleLens.ALGORITHM:
        return [
            f"{lead}结合你和「{topic}」相关的工作，数据或特征怎么用、指标怎么定、训练或推理怎么落到可复现？",
            f"{lead}不要讲论文概念：就「{focus}」，举一次你做过的实验或上线，输入、评估和失败怎么处理？",
        ]
    if lens is RoleLens.PRODUCT:
        return [
            f"{lead}结合「{topic}」，你怎么判断需求、方案怎么取舍、上线后用什么结果验收？",
            f"{lead}就「{focus}」讲一次你推进过的功能：目标用户、关键权衡，以及你如何验证有没有做成。",
        ]
    return [
        f"{lead}结合你和「{topic}」相关的项目，当时怎么落地的？怎么验证效果，出问题怎么收？",
        f"{lead}不要讲概念：就「{focus}」，举一次你亲手做的，步骤、观测指标和失败处理分别是什么？",
    ]


def _expected_points(
    intent: InterviewIntent,
    lens: RoleLens,
    probe: str,
    uncovered: str,
) -> list[str]:
    """降级尺：2–3 条短要点，评测仍按此定级。"""
    if intent is InterviewIntent.FOLLOW_UP:
        first = _clip_point(uncovered, "上一答未讲清的点")
        return [first, "当时具体怎么处理", "结果如何验证"]
    if intent is InterviewIntent.WRAP_UP:
        return ["补充哪次实际操作", "怎么验收或验证", "踩过什么坑"]
    probe_point = _clip_point(probe, "") if probe else ""
    if lens is RoleLens.ALGORITHM:
        points = ["数据或特征怎么用", "指标怎么定", "如何复现或上线"]
    elif lens is RoleLens.PRODUCT:
        points = ["需求怎么判断", "方案如何取舍", "效果怎么验证"]
    else:
        points = ["怎么落地实现", "如何验证或观测", "失败怎么处理"]
    if probe_point and probe_point not in points and len(probe_point) >= 2:
        return [probe_point, points[0], points[1]]
    return points
