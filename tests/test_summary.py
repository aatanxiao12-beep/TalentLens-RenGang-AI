"""总结评估：假 Gateway 通路与材料打包。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.domain.grade import EvidenceGrade
from src.domain.interview import HistoryKind, InterviewHistoryItem, InterviewStatus, create_interview_session
from src.domain.report import InterviewReport
from src.summary import summarize_interview
from src.summary.context import report_context
from src.summary.exceptions import SummaryError
from tests.fakes import ScriptedGateway


def test_summarize_interview_returns_report(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match, session_id="sumtest00001")
    session.status = InterviewStatus.COMPLETED
    session.history.extend(
        [
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="滚动发布怎么做？", focus_name="Kubernetes"),
            InterviewHistoryItem(
                kind=HistoryKind.ANSWER,
                text="按批次切流量。",
                grade=EvidenceGrade.CLEAR,
                evaluation="有场景",
                shallow=False,
            ),
        ]
    )
    report = summarize_interview(session, gateway=ScriptedGateway())
    assert isinstance(report, InterviewReport)
    assert report.match_grade is EvidenceGrade.CLEAR
    assert len(report.radar) >= 4
    assert report.strengths and report.weaknesses and report.suggestions


def test_report_context_pairs_turns(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.history.extend(
        [
            InterviewHistoryItem(kind=HistoryKind.QUESTION, text="Q1？", focus_name="Kubernetes"),
            InterviewHistoryItem(kind=HistoryKind.ANSWER, text="A1", grade=EvidenceGrade.CLEAR, evaluation="ok"),
        ]
    )
    ctx = report_context(session)
    assert "email" not in (ctx["candidate"].get("basic_info") or {})
    assert ctx["interview"]["turns"][0]["question"] == "Q1？"
    assert ctx["interview"]["turns"][0]["answer"] == "A1"
    assert ctx["interview"]["turns"][0]["grade"] == "clear"
    assert ctx["match"]["covered_must"]


def test_interview_report_rejects_too_few_radar_axes() -> None:
    with pytest.raises(ValidationError):
        InterviewReport(
            summary="x",
            match_grade="partial",
            match_comment="x",
            radar=[{"name": "A", "grade": "partial"}],
            strengths=[{"title": "a", "detail": "b"}],
            weaknesses=[{"title": "a", "detail": "b"}],
            suggestions=[{"title": "a", "detail": "b"}],
        )


def test_summarize_retries_then_succeeds(candidate, job, match) -> None:
    ok = ScriptedGateway()._default("interview_report")
    gw = ScriptedGateway(queued={"interview_report": ["not-json", ok]})
    session = create_interview_session(candidate, job, match)
    report = summarize_interview(session, gateway=gw)
    assert report.match_grade is EvidenceGrade.CLEAR


def test_interview_report_rejects_numeric_or_chinese_grade() -> None:
    payload = dict(
        summary="x",
        match_comment="x",
        radar=[
            {"name": "A", "grade": "clear"},
            {"name": "B", "grade": "clear"},
            {"name": "C", "grade": "clear"},
            {"name": "D", "grade": "clear"},
        ],
        strengths=[{"title": "a", "detail": "b"}],
        weaknesses=[{"title": "a", "detail": "b"}],
        suggestions=[{"title": "a", "detail": "b"}],
    )
    with pytest.raises(ValidationError):
        InterviewReport(match_grade=70, **payload)
    with pytest.raises(ValidationError):
        InterviewReport(match_grade="良好", **payload)
    with pytest.raises(ValidationError):
        InterviewReport(
            match_grade="clear",
            **{**payload, "radar": [{"name": "A", "grade": "70"}] * 4},
        )


def test_summarize_fails_after_retry(candidate, job, match) -> None:
    gw = ScriptedGateway(queued={"interview_report": ["{}", "{}"]})
    session = create_interview_session(candidate, job, match)
    with pytest.raises(SummaryError):
        summarize_interview(session, gateway=gw)
