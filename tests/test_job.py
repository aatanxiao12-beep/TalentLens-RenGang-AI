"""岗位画像与人岗对照：空输入校验 + 假 Gateway 通路。"""

from __future__ import annotations

import pytest

from src.domain.match import InterviewTaskTarget
from src.job import parse_job, parse_match
from src.job.exceptions import EmptyJobInputError, MatchReportError
from tests.fakes import ScriptedGateway


def test_parse_job_rejects_empty_title() -> None:
    with pytest.raises(EmptyJobInputError):
        parse_job("", "一段 JD", gateway=ScriptedGateway())


def test_parse_job_rejects_empty_jd() -> None:
    with pytest.raises(EmptyJobInputError):
        parse_job("Java开发工程师", "  ", gateway=ScriptedGateway())


def test_parse_job_with_scripted_gateway() -> None:
    job = parse_job("Java开发工程师", "负责 K8s 上的 Java 服务。", gateway=ScriptedGateway())
    assert job.title == "Java开发工程师"
    assert job.source_jd
    skill_names = {item.name.lower() for item in job.skills}
    assert "kubernetes" in skill_names


def test_parse_match_appends_missing_covered_must(candidate, job) -> None:
    report = parse_match(candidate, job, gateway=ScriptedGateway())
    names = [task.name for task in report.interview_tasks]
    assert "滚动发布" in names
    assert "Kubernetes" in names
    targets = {task.name: task.target for task in report.interview_tasks}
    assert targets["Kubernetes"] == InterviewTaskTarget.COVERED_MUST
    assert report.interview_guidance


def test_parse_match_rejects_wrong_types(job) -> None:
    with pytest.raises(MatchReportError):
        parse_match("not-a-profile", job, gateway=ScriptedGateway())  # type: ignore[arg-type]
