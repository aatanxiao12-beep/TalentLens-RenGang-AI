"""Prompt 文件在位，出题/评测约束写进正文。"""

from __future__ import annotations

from src.prompts.loader import load_prompt


def test_ask_prompt_requires_question_and_points() -> None:
    spec = load_prompt("interview/ask.md")
    assert spec.purpose
    assert '{"question"' in spec.body.replace(" ", "")
    assert "expected_points" in spec.body
    assert "asked_questions" in spec.body
    assert "recent_turns" in spec.body
    assert "earlier_turns" in spec.body
    assert "变体" in spec.body or "同义" in spec.body
    assert "禁止输出" in spec.body
    assert "focus_name" in spec.body


def test_evaluate_prompt_requires_eight_rounds_before_end() -> None:
    spec = load_prompt("interview/evaluate.md")
    assert "next_route" in spec.body
    assert "8" in spec.body
    assert "can_end" in spec.body
    assert "follow_up" in spec.body
    for grade in ("none", "shallow", "partial", "clear", "verified"):
        assert grade in spec.body
    assert "expected_points" in spec.body
    assert "禁止输出 score" in spec.body
    assert "自我评分" in spec.body
    assert "命令口吻" in spec.body


def test_reporter_prompt_uses_five_grades_not_scores() -> None:
    spec = load_prompt("summary/reporter.md")
    assert "match_grade" in spec.body
    for grade in ("none", "shallow", "partial", "clear", "verified"):
        assert grade in spec.body
    for label in ("不匹配", "较弱", "一般", "良好", "优秀"):
        assert label in spec.body
    assert "禁止把各级" in spec.body or "平均" in spec.body
    assert "禁止输出 score" in spec.body
