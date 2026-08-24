"""阶段测试共用画像夹具。"""

from __future__ import annotations

import pytest

from src.domain.candidate import BasicInfo, CandidateProfile, Experience, Skill
from src.domain.job import JobProfile, RequirementPriority, RoleFamily, SkillKind, SkillRequirement
from src.domain.match import (
    CoveredMust,
    Gap,
    InterviewTask,
    InterviewTaskTarget,
    MatchReport,
    ToVerify,
)


@pytest.fixture
def candidate() -> CandidateProfile:
    return CandidateProfile(
        basic_info=BasicInfo(
            name="张三",
            email="zhangsan@example.com",
            location="杭州",
            years_of_experience=3,
            current_title="Java工程师",
        ),
        skills=[Skill(name="Kubernetes"), Skill(name="Java")],
        experience=[
            Experience(
                company="某某科技公司",
                position="Java工程师",
                technologies=["Kubernetes", "Java"],
                achievements=["做过滚动发布"],
            )
        ],
    )


@pytest.fixture
def job() -> JobProfile:
    return JobProfile(
        title="Java开发工程师",
        source_title="Java开发工程师",
        source_jd="负责 Java 服务与 Kubernetes 交付。熟悉 Istio 加分。",
        role_family=RoleFamily.BACKEND,
        skills=[
            SkillRequirement(name="Kubernetes", kind=SkillKind.INFRA, priority=RequirementPriority.MUST),
            SkillRequirement(name="Java", kind=SkillKind.LANGUAGE, priority=RequirementPriority.MUST),
        ],
    )


@pytest.fixture
def match() -> MatchReport:
    return MatchReport(
        covered_must=[CoveredMust(name="Kubernetes", note="简历写了")],
        to_verify=[ToVerify(name="滚动发布", why="深度不明", probe="切流量")],
        gaps=[Gap(name="Istio", priority="preferred")],
        interview_tasks=[
            InterviewTask(
                target=InterviewTaskTarget.COVERED_MUST,
                name="Kubernetes",
                reason="简历声称具备，面试仍应核实",
            ),
            InterviewTask(
                target=InterviewTaskTarget.TO_VERIFY,
                name="滚动发布",
                reason="深度不明",
                probe="切流量",
            ),
            InterviewTask(
                target=InterviewTaskTarget.GAP,
                name="Istio",
                reason="JD 加分项未见",
            ),
        ],
        interview_guidance="任务书是参考不是白名单",
    )
