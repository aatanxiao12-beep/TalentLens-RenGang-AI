"""可选：真实 LLM 冒烟。默认跳过。

命令行：
    set TALENTLENS_LIVE=1
    python -m pytest -m live -q
"""

from __future__ import annotations

import os

import pytest

from src.interview import continue_interview, start_interview
from src.job import parse_job, parse_match
from src.llm.gateway import LLMGatewayError, create_gateway

pytestmark = pytest.mark.live


def _live_enabled() -> bool:
    return (os.getenv("TALENTLENS_LIVE") or "").strip().lower() in {"1", "true", "yes"}


@pytest.fixture
def live_gateway():
    if not _live_enabled():
        pytest.skip("未设置 TALENTLENS_LIVE=1，跳过真实 LLM")
    try:
        return create_gateway(temperature=0, max_tokens=2048)
    except LLMGatewayError as exc:
        pytest.skip(f"未配置 LLM: {exc}")


def test_live_job_match_interview_one_turn(candidate, live_gateway) -> None:
    job = parse_job(
        "Java开发工程师",
        "负责 Java 后端与 Kubernetes 交付，熟悉滚动发布。Istio 加分。",
        gateway=live_gateway,
    )
    assert job.title
    report = parse_match(candidate, job, gateway=live_gateway)
    assert report.interview_tasks
    session = start_interview(candidate, job, report, gateway=live_gateway)
    assert session.current_question
    session = continue_interview(
        session,
        "我用 Deployment 分批滚动，观察错误率再切流量。",
        gateway=live_gateway,
    )
    assert session.last_grade is not None
    assert session.question_count() >= 1
