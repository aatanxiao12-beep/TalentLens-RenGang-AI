"""测试用假 Gateway：按 json_schema_name 返回脚本化 JSON，不打真实模型。"""

from __future__ import annotations

import json
from typing import Any

from src.llm.gateway import LLMResponse


class ScriptedGateway:
    """按调用类型吐预设 JSON。队列用完后走默认回复。"""

    def __init__(self, queued: dict[str, list[str]] | None = None) -> None:
        self.queued = queued or {}
        self.calls: list[dict[str, Any]] = []
        self.ask_count = 0

    def invoke(self, messages: list[dict[str, str]], **kwargs: Any) -> LLMResponse:
        name = kwargs.get("json_schema_name") or "response"
        self.calls.append({"name": name, "messages": messages, "kwargs": kwargs})
        queue = self.queued.get(name)
        if queue:
            content = queue.pop(0)
        else:
            content = self._default(name)
        return LLMResponse(content=content, model="scripted")

    def _default(self, name: str) -> str:
        if name == "ask_proposal":
            self.ask_count += 1
            return json.dumps(
                {
                    "question": f"第{self.ask_count}题：当时具体怎么做的？",
                    "expected_points": ["具体做法", "场景或范围", "结果或取舍"],
                },
                ensure_ascii=False,
            )
        if name == "answer_evaluation":
            return json.dumps(
                {
                    "grade": "clear",
                    "comment": "有场景和做法",
                    "next_route": "switch",
                    "route_reason": "本方向已讲清",
                },
                ensure_ascii=False,
            )
        if name == "interview_report":
            return json.dumps(
                {
                    "summary": "当场能讲清发布流程，排障与中间件深度不足，建议有条件进入下一轮。",
                    "match_grade": "clear",
                    "match_comment": "硬技能基本覆盖，滚动发布细节仍偏浅。",
                    "radar": [
                        {"name": "Kubernetes", "grade": "clear", "evidence": "做过滚动发布，回滚说不清。"},
                        {"name": "Java", "grade": "clear", "evidence": "能讲服务拆分。"},
                        {"name": "滚动发布", "grade": "partial", "evidence": "缺指标与批次策略。"},
                        {"name": "问题排查", "grade": "shallow", "evidence": "本场答得浅。"},
                    ],
                    "strengths": [{"title": "有发布经验", "detail": "能描述分批切流量。"}],
                    "weaknesses": [{"title": "排障偏浅", "detail": "缺少一次完整故障链。"}],
                    "suggestions": [{"title": "补故障复盘", "detail": "写清发现、定位、止损、复盘。"}],
                },
                ensure_ascii=False,
            )
        if name == "match_report":
            return json.dumps(
                {
                    "covered_must": [{"name": "Kubernetes", "note": "简历写了 K8s"}],
                    "gaps": [{"name": "Istio", "priority": "preferred"}],
                    "to_verify": [
                        {
                            "name": "滚动发布",
                            "why": "简历提到但深度不明",
                            "probe": "切流量与回滚",
                        }
                    ],
                    "interview_tasks": [
                        {
                            "target": "to_verify",
                            "name": "滚动发布",
                            "reason": "深度不明",
                            "probe": "切流量",
                        }
                    ],
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "title": "Java开发工程师",
                "role_family": "backend",
                "seniority": "mid",
                "summary": "负责后端服务与容器化交付。",
                "skills": [
                    {"name": "Kubernetes", "kind": "infra", "priority": "must"},
                    {"name": "Java", "kind": "language", "priority": "must"},
                ],
                "responsibilities": [{"text": "维护 K8s 上的 Java 服务"}],
                "interview_focus": [{"topic": "Kubernetes", "reason": "JD 硬性要求"}],
            },
            ensure_ascii=False,
        )
