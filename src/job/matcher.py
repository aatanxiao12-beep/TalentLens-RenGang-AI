"""岗位 Agent 第二步：CandidateProfile + JobProfile → MatchReport。

一次 JSON，Pydantic 校验；失败 retry 1 次。不做规则匹配、不打总分。
MatchReport 给后续面试模型当参考，不限制只能问任务书里的项。
"""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import ValidationError

from src.domain.candidate import BasicInfo, CandidateProfile
from src.domain.job import JobProfile
from src.domain.match import CoveredMust, InterviewTask, InterviewTaskTarget, MatchReport
from src.job.exceptions import MatchReportError
from src.llm.gateway import LLMGateway, LLMGatewayError, create_gateway
from src.prompts.loader import load_prompt
from src.resume.redact import slim_unmapped_for_llm
from src.utils.logger import get_logger

PROMPT_FILE = "job/job_matcher.md"

logger = get_logger("job.match")

# 对照报告字段多，需高于面试单轮输出上限
_MATCH_MAX_TOKENS = 8192

_CANDIDATE_DROP = (
    "profile_id",
    "candidate_id",
    "resume_id",
    "extraction_warnings",
    "extraction_notes",
    "social_links",
)
_BASIC_KEEP = ("location", "years_of_experience", "current_title", "target_role")


class JobMatcher:
    """LLM 人岗对照。温度 0。Schema 失败 retry 1 次。"""

    def __init__(self, gateway: LLMGateway) -> None:
        self.gateway = gateway
        self.prompt = load_prompt(PROMPT_FILE)

    def compile(self, candidate: CandidateProfile, job: JobProfile) -> MatchReport:
        messages = [
            {"role": "system", "content": self.prompt.body},
            {"role": "user", "content": _user_payload(candidate, job)},
        ]
        try:
            report = self._call(messages)
        except (LLMGatewayError, ValueError, ValidationError, json.JSONDecodeError) as exc:
            logger.warning("job matcher first attempt failed: %s", exc)
            retry = messages + [
                {
                    "role": "user",
                    "content": (
                        "上次输出无法通过 MatchReport Schema。"
                        "请只返回合法 JSON 对象，不要 Markdown，不要 fit_score。"
                        "若内容过长，每条 note/reason 保持一两句，不要重复罗列。"
                    ),
                }
            ]
            try:
                report = self._call(retry)
            except (LLMGatewayError, ValueError, ValidationError, json.JSONDecodeError) as exc2:
                raise MatchReportError(f"人岗匹配报告失败: {exc2}") from exc2
        return _finalize_report(report)

    def _call(self, messages: list[dict[str, str]]) -> MatchReport:
        response = self.gateway.invoke(
            messages,
            temperature=0,
            max_tokens=_MATCH_MAX_TOKENS,
            json_schema=MatchReport.model_json_schema(),
            json_schema_name="match_report",
        )
        data = _loads_json_object(response.content)
        data = _keep_fields(data, MatchReport)
        return MatchReport.model_validate(data)


def _user_payload(candidate: CandidateProfile, job: JobProfile) -> str:
    return json.dumps(
        {
            "candidate": _slim_candidate(
                candidate.model_dump(mode="json", exclude_none=True)
            ),
            "job": _slim_job(job),
            "output_schema": MatchReport.model_json_schema(),
        },
        ensure_ascii=False,
    )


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


def _slim_job(profile: JobProfile) -> dict[str, Any]:
    """去掉 JD 原文，避免和结构化字段重复占上下文。"""
    data = profile.model_dump(mode="json", exclude_none=True)
    data.pop("source_jd", None)
    data.pop("extraction_notes", None)
    return data


def _loads_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("模型未返回 JSON 对象")
    return data


def _keep_fields(data: dict[str, Any], model: type[MatchReport]) -> dict[str, Any]:
    allowed = set(model.model_fields)
    return {key: value for key, value in data.items() if key in allowed}


_DEFAULT_GUIDANCE = (
    "interview_tasks 与对照列表是出题参考，不是白名单。"
    "简历写过的 must 技能（如 K8s）仍应追问实际操作与深度；"
    "面试模型可围绕参考焦点自由出题，不必逐条照念，也不必回避 covered_must。"
)


def _finalize_report(report: MatchReport) -> MatchReport:
    """补齐参考焦点与引导语。不删模型多写的任务，不限制后续出题。"""
    if not (report.interview_guidance or "").strip():
        report.interview_guidance = _DEFAULT_GUIDANCE
    report.interview_tasks = _merge_reference_tasks(report)
    return report


def _merge_reference_tasks(report: MatchReport) -> list[InterviewTask]:
    """有任务书则保留，并补上缺失的 covered_must；全空则按建议顺序生成。"""
    if report.interview_tasks:
        return _append_missing_covered(report.interview_tasks, report.covered_must)

    tasks: list[InterviewTask] = []
    for item in report.to_verify:
        tasks.append(
            _task(
                InterviewTaskTarget.TO_VERIFY,
                item.name,
                item.why,
                item.probe,
            )
        )
    for item in report.covered_must:
        tasks.append(
            _task(
                InterviewTaskTarget.COVERED_MUST,
                item.name,
                item.note or "简历声称具备该硬性技能，面试仍应核实实际能力",
                None,
            )
        )
    for item in report.gaps:
        if item.priority != "must":
            continue
        tasks.append(
            _task(
                InterviewTaskTarget.GAP,
                item.name,
                item.note or "JD 硬性要求，简历未见对应证据",
                None,
            )
        )
    for item in report.gaps:
        if item.priority == "must":
            continue
        tasks.append(
            _task(
                InterviewTaskTarget.GAP,
                item.name,
                item.note or "JD 加分项，简历未见对应证据",
                None,
            )
        )
    return tasks


def _append_missing_covered(
    tasks: list[InterviewTask],
    covered: list[CoveredMust],
) -> list[InterviewTask]:
    """模型漏写已声称的 must 时补进参考列表，不覆盖它已写的其它焦点。"""
    seen = {task.name.strip().lower() for task in tasks if task.name}
    extra: list[InterviewTask] = []
    for item in covered:
        key = (item.name or "").strip().lower()
        if not key or key in seen:
            continue
        extra.append(
            _task(
                InterviewTaskTarget.COVERED_MUST,
                item.name,
                item.note or "简历声称具备该硬性技能，面试仍应核实实际能力",
                None,
            )
        )
        seen.add(key)
    if not extra:
        return tasks
    return tasks + extra


def _task(
    target: InterviewTaskTarget,
    name: str,
    reason: str,
    probe: str | None,
) -> InterviewTask:
    return InterviewTask(target=target, name=name, reason=reason, probe=probe)


def parse_match(
    candidate: CandidateProfile,
    job: JobProfile,
    *,
    gateway: Optional[LLMGateway] = None,
) -> MatchReport:
    """人岗匹配报告对外接口。未配置 LLM 时抛 MatchReportError。"""
    if not isinstance(candidate, CandidateProfile):
        raise MatchReportError("candidate 必须是 CandidateProfile")
    if not isinstance(job, JobProfile):
        raise MatchReportError("job 必须是 JobProfile")
    try:
        llm = gateway if gateway is not None else create_gateway(temperature=0, max_tokens=8192)
    except LLMGatewayError as exc:
        raise MatchReportError(f"未配置 LLM，无法生成匹配报告: {exc}") from exc
    return JobMatcher(llm).compile(candidate, job)
