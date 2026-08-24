"""出题模型的上下文工程（材料层）。会话 history 全文仍落盘，这里只组给 ask 的视图。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.domain.candidate import BasicInfo
from src.domain.interview import HistoryKind, InterviewHistoryItem, InterviewIntent, InterviewSession, InterviewStage
from src.interview.exceptions import InterviewAnswerTooLongError, InterviewError
from src.interview.scenario import SCENARIO_FOCUS_NAME
from src.resume.redact import slim_unmapped_for_llm

_CANDIDATE_DROP = (
    "profile_id",
    "candidate_id",
    "resume_id",
    "extraction_warnings",
    "extraction_notes",
    "social_links",
)
_BASIC_KEEP = ("location", "years_of_experience", "current_title", "target_role")
_QUESTION_PUNCT = set("？?。.!！,，、;；:：\"'“”‘’")

# 出题只看最近这么多轮的回答原文；更早轮次省略回答，避免早期长文干扰追问。
RECENT_FULL_ROUNDS = 2
# 单答上限。中文约 1 字 ≈ 1 token，2000 足够一场口述/打字详答，挡住粘贴炸弹。
MAX_ANSWER_TOKENS = 2000


@dataclass(frozen=True)
class LastQA:
    """最近一答及其对应问题与出题要点。"""

    question: str
    answer: str
    expected_points: list[str]


def asked_questions(session: InterviewSession) -> list[str]:
    """本场已问出的题干，按时间顺序。供出题去重。"""
    return [item.text for item in session.history if item.kind == HistoryKind.QUESTION]


def normalize_question(text: str) -> str:
    """去掉空白和标点，用于原文撞车检测。变体仍靠 prompt。"""
    chars: list[str] = []
    for ch in (text or "").strip().lower():
        if ch.isspace() or ch in _QUESTION_PUNCT:
            continue
        chars.append(ch)
    return "".join(chars)


def is_duplicate_question(question: str, asked: list[str]) -> bool:
    key = normalize_question(question)
    if not key:
        return False
    return any(normalize_question(item) == key for item in asked)


def estimate_tokens(text: str) -> int:
    """粗算 token：CJK 按 1 字 1 token，其余约 4 字符 1 token。偏保守，只用于拦截。"""
    cjk = 0
    other = 0
    for ch in text or "":
        if ch.isspace():
            continue
        code = ord(ch)
        if (
            0x4E00 <= code <= 0x9FFF
            or 0x3400 <= code <= 0x4DBF
            or 0xF900 <= code <= 0xFAFF
            or 0x3040 <= code <= 0x30FF
            or 0xAC00 <= code <= 0xD7AF
        ):
            cjk += 1
        else:
            other += 1
    return cjk + (other + 3) // 4


def guard_incoming_answer(text: str) -> str:
    """写入会话前拦截空答和超长答。超长不截断、不落盘，让调用方重答。"""
    stripped = (text or "").strip()
    if not stripped:
        raise InterviewError("回答不能为空")
    tokens = estimate_tokens(stripped)
    if tokens > MAX_ANSWER_TOKENS:
        raise InterviewAnswerTooLongError(
            f"回答过长（约 {tokens} token，上限 {MAX_ANSWER_TOKENS}）。"
            "请压缩后再答，不要粘贴大段文本。"
        )
    return stripped


# switch 题干禁止以此类短语起句（续聊上一答）
_SWITCH_LEAD_BANNED = (
    "你刚才提到",
    "既然你提到",
    "你刚才说",
    "既然你说",
    "刚才你提到",
    "刚才你说",
    "你提到",
)


def session_context(session: InterviewSession) -> dict[str, Any]:
    """给出题模型的材料：精简画像 + 题干整表 + 近轮原文 + 早轮省略回答。"""
    asked = asked_questions(session)
    earlier, recent = _split_turns(session)
    intent = session.intent
    ctx: dict[str, Any] = {
        "intent": intent.value if intent else None,
        "current_focus_name": session.current_focus_name,
        "current_focus_target": session.current_focus_target,
        "current_focus_task": _current_focus_task(session),
        "points_already_on_focus": _points_already_on_focus(session),
        "follow_ups_on_focus": session.follow_ups_on_focus,
        "elapsed_minutes": session.elapsed_minutes,
        "question_count": session.question_count(),
        "interview_guidance": session.match.interview_guidance,
        "interview_tasks": [t.model_dump(mode="json") for t in session.match.interview_tasks],
        "candidate": _slim_candidate(session.candidate.model_dump(mode="json", exclude_none=True)),
        "job": _slim_job(session.job.model_dump(mode="json", exclude_none=True)),
        "asked_questions": asked,
        "earlier_turns": earlier,
        "recent_turns": recent,
        "awaiting": session.awaiting_answer(),
        "last_question": session.current_question,
    }
    if intent is InterviewIntent.SWITCH:
        # 换方向时不给上一答原文，避免模型沿旧话题续问
        ctx["recent_turns"] = _recent_turns_for_switch(recent)
        ctx["switch_ask_note"] = (
            "已换方向：以 current_focus_task.probe（或 reason）出技术场景题；"
            "默认考机制/协作/失败路径，勿默认点名简历项目；"
            "勿续上一答，勿用「你提到/你刚才」句式，勿模仿 last_question 句式。"
        )
        # 仅作可选参考，出题不应默认扣死这些项目
        ctx["resume_projects_for_focus"] = _resume_projects_brief(session)
    if intent is InterviewIntent.OPEN and session.interview_stage is not InterviewStage.SCENARIO:
        ctx["open_ask_note"] = (
            "开场粗粒度：只核实本方向 1 个核心能力（角色/是否亲手做过）；"
            "expected_points 最多 2 条；可用岗位技术点开场，不必先绑简历项目名；"
            "不要一次问架构+集成+挑战等多层细节。"
        )
    if session.interview_stage is InterviewStage.SCENARIO and session.active_scenario is not None:
        scen = session.active_scenario
        asked_scen = sum(
            1
            for item in session.history
            if item.kind == HistoryKind.QUESTION
            and (item.focus_name or "").strip() == SCENARIO_FOCUS_NAME
        )
        ctx["rag_ask_mode"] = "scenario_follow_up" if asked_scen >= 1 else "scenario_open"
        ctx["enterprise_snippets"] = [
            {
                "chunk_id": scen.chunk_id,
                "scenario_id": scen.scenario_id,
                "title": scen.title,
                "snippet": scen.snippet,
                "expected_point_hints": list(scen.expected_point_hints),
                "score": scen.score,
                "rag_role": "scenario_probe",
            }
        ]
        ctx["scenario_ask_note"] = (
            "情景综合阶段：必须基于 enterprise_snippets 中的同一条企业情景出题；"
            "第 1 轮改写成口语故障/约束情景题；第 2 轮追问同一情景的下一层（勿换 SCN）。"
            if asked_scen < 1
            else "情景综合第 2 轮：咬住上一答与同一条 snippet，深挖缺口；禁止另起情景。"
        )
    else:
        ctx["rag_ask_mode"] = None
        ctx["enterprise_snippets"] = []
    return ctx


def last_qa(session: InterviewSession) -> LastQA:
    """最近一答及其对应问题，供评测节点使用。读的是落盘全文，不是出题视图。"""
    answer = ""
    question = ""
    points: list[str] = []
    for item in reversed(session.history):
        if item.kind == HistoryKind.ANSWER and not answer:
            answer = item.text
        elif item.kind == HistoryKind.QUESTION and answer:
            question = item.text
            points = list(item.expected_points or [])
            break
    return LastQA(question=question, answer=answer, expected_points=points)


def _split_turns(session: InterviewSession) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """按问答对切开：最近 RECENT_FULL_ROUNDS 轮留回答原文，更早轮省略回答。"""
    rounds = _qa_rounds(session)
    cut = max(0, len(rounds) - RECENT_FULL_ROUNDS)
    earlier = [_turn_view(question, answer, full_answer=False) for question, answer in rounds[:cut]]
    recent = [_turn_view(question, answer, full_answer=True) for question, answer in rounds[cut:]]
    return earlier, recent


def _qa_rounds(session: InterviewSession) -> list[tuple[InterviewHistoryItem, InterviewHistoryItem]]:
    rounds: list[tuple[InterviewHistoryItem, InterviewHistoryItem]] = []
    pending: InterviewHistoryItem | None = None
    for item in session.history:
        if item.kind == HistoryKind.QUESTION:
            pending = item
        elif item.kind == HistoryKind.ANSWER and pending is not None:
            rounds.append((pending, item))
            pending = None
    return rounds


def _turn_view(
    question: InterviewHistoryItem,
    answer: InterviewHistoryItem,
    *,
    full_answer: bool,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "question": question.text,
        "focus_name": question.focus_name,
        "focus_target": question.focus_target,
        "expected_points": question.expected_points,
        "grade": answer.grade.value if answer.grade else None,
        "comment": answer.evaluation,
    }
    if full_answer:
        row["answer"] = answer.text
    else:
        row["answer_omitted"] = True
    return row


def _slim_candidate(data: dict[str, Any]) -> dict[str, Any]:
    info = BasicInfo.model_validate(data.get("basic_info") or {})
    for key in _CANDIDATE_DROP:
        data.pop(key, None)
    kept = {key: info.model_dump(mode="json")[key] for key in _BASIC_KEEP if getattr(info, key, None) is not None}
    if kept:
        data["basic_info"] = kept
    else:
        data.pop("basic_info", None)
    raw_unmap = data.get("unmapped_blocks")
    if isinstance(raw_unmap, list):
        slimmed = slim_unmapped_for_llm(raw_unmap, info)
        if slimmed:
            data["unmapped_blocks"] = slimmed
        else:
            data.pop("unmapped_blocks", None)
    return data


def _slim_job(data: dict[str, Any]) -> dict[str, Any]:
    data.pop("source_jd", None)
    data.pop("extraction_notes", None)
    return data


def _normalize_point(text: str) -> str:
    """要点去空白，供 follow_up 去重比对。"""
    return "".join((text or "").split()).lower()


def _points_already_on_focus(session: InterviewSession) -> list[str]:
    """当前焦点下，历史题目已写过的 expected_points（follow_up 不得整表重复）。"""
    focus_key = (session.current_focus_name or "").strip().lower()
    if not focus_key:
        return []
    points: list[str] = []
    for item in session.history:
        if item.kind != HistoryKind.QUESTION:
            continue
        if (item.focus_name or "").strip().lower() != focus_key:
            continue
        points.extend(item.expected_points or [])
    return points


def _current_focus_task(session: InterviewSession) -> dict[str, Any] | None:
    """与 current_focus_name 对应的 interview_task，供 switch/open 锚定 probe。"""
    focus_key = (session.current_focus_name or "").strip().lower()
    if not focus_key:
        return None
    for task in session.match.interview_tasks:
        if (task.name or "").strip().lower() != focus_key:
            continue
        return {
            "name": task.name,
            "target": task.target.value if hasattr(task.target, "value") else task.target,
            "reason": task.reason,
            "probe": task.probe,
        }
    return None


def follow_up_points_duplicate(session: InterviewSession, points: list[str]) -> bool:
    """follow_up 要点是否与当前焦点已问要点完全重复（无新缺口）。"""
    prior = {_normalize_point(p) for p in _points_already_on_focus(session) if _normalize_point(p)}
    if not prior:
        return False
    new = [_normalize_point(p) for p in points if _normalize_point(p)]
    return bool(new) and all(p in prior for p in new)


def focus_keyword_in_question(focus_name: str, question: str) -> bool:
    """题干须包含焦点名或其有意义的片段（供 switch 校验）。"""
    focus = (focus_name or "").strip()
    q = (question or "").strip()
    if not focus or not q:
        return False
    if focus in q:
        return True
    for part in re.split(r"[/\s、·\-]+", focus):
        piece = part.strip()
        if not piece:
            continue
        if re.fullmatch(r"[A-Za-z]+", piece):
            if len(piece) >= 3 and re.search(rf"\b{re.escape(piece)}\b", q, re.IGNORECASE):
                return True
            continue
        if len(piece) >= 2 and piece in q:
            return True
        cjk = "".join(ch for ch in piece if "\u4e00" <= ch <= "\u9fff")
        for i in range(len(cjk)):
            for length in range(2, len(cjk) - i + 1):
                if cjk[i : i + length] in q:
                    return True
    return False


def switch_question_invalid(session: InterviewSession, question: str) -> str | None:
    """switch 题干校验；通过返回 None，否则返回拒绝原因。"""
    q = (question or "").strip()
    if not q:
        return "题干为空"
    for prefix in _SWITCH_LEAD_BANNED:
        if q.startswith(prefix):
            return f"switch 题干不得以「{prefix}」开头"
    focus = (session.current_focus_name or "").strip()
    if focus and not focus_keyword_in_question(focus, q):
        return f"switch 题干须体现当前焦点「{focus}」的关键词"
    return None


def switch_points_duplicate_last(session: InterviewSession, points: list[str]) -> bool:
    """switch 要点是否与上一题完全相同（换焦后撞车）。"""
    qa = last_qa(session)
    if not qa.expected_points:
        return False
    prior = sorted({_normalize_point(p) for p in qa.expected_points if _normalize_point(p)})
    new = sorted({_normalize_point(p) for p in points if _normalize_point(p)})
    return bool(new) and new == prior


def open_proposal_invalid(expected_points: list[str]) -> str | None:
    """open 开场要点不宜过多。"""
    if len(expected_points) > 2:
        return "open 的 expected_points 最多 2 条"
    return None


def _recent_turns_for_switch(recent: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """switch 时只保留覆盖元数据，去掉问答原文。"""
    rows: list[dict[str, Any]] = []
    for row in recent:
        rows.append(
            {
                "focus_name": row.get("focus_name"),
                "grade": row.get("grade"),
                "answer_omitted": True,
                "question_omitted": True,
            }
        )
    return rows


def _resume_projects_brief(session: InterviewSession) -> list[dict[str, str]]:
    """简历项目摘要，供 switch 结合新焦点选题。"""
    rows: list[dict[str, str]] = []
    for project in (session.candidate.projects or [])[:3]:
        name = (project.name or "").strip()
        if not name:
            continue
        tech = "、".join((project.technologies or [])[:4])
        rows.append({"name": name, "technologies": tech})
    return rows
