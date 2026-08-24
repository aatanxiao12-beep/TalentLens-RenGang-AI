"""组出总结评估用的材料：岗位 + 简历精简 + 对照 + 当场问答。"""

from __future__ import annotations

from typing import Any

from src.domain.interview import HistoryKind, InterviewSession
from src.interview.context import session_context
from src.interview.router import completed_qa_rounds


def report_context(session: InterviewSession) -> dict[str, Any]:
    """去掉联系方式与 JD 原文；问答收成轮次，便于模型对照。"""
    base = session_context(session)
    turns: list[dict[str, Any]] = []
    pending_q: dict[str, Any] | None = None
    for item in session.history:
        if item.kind == HistoryKind.QUESTION:
            pending_q = {
                "question": item.text,
                "focus_name": item.focus_name,
                "focus_target": item.focus_target,
                "expected_points": item.expected_points,
            }
        elif item.kind == HistoryKind.ANSWER and pending_q is not None:
            turns.append(
                {
                    **pending_q,
                    "answer": item.text,
                    "grade": item.grade.value if item.grade else None,
                    "comment": item.evaluation,
                    "shallow": item.shallow,
                }
            )
            pending_q = None
    return {
        "job": base["job"],
        "candidate": base["candidate"],
        "match": {
            "covered_must": [item.model_dump(mode="json") for item in session.match.covered_must],
            "to_verify": [item.model_dump(mode="json") for item in session.match.to_verify],
            "gaps": [item.model_dump(mode="json") for item in session.match.gaps],
            "interview_tasks": base["interview_tasks"],
            "interview_guidance": session.match.interview_guidance,
        },
        "interview": {
            "session_id": session.session_id,
            "status": session.status.value,
            "elapsed_minutes": session.elapsed_minutes,
            "question_count": session.question_count(),
            "completed_qa_rounds": completed_qa_rounds(session),
            "foci_asked": session.foci_asked,
            "turns": turns,
        },
    }
