"""CandidateProfile 语义填槽。只返回 ProfilePatchSet（patch = 槽位补丁），不写库。"""

from __future__ import annotations

import json
from typing import Optional

from src.domain.candidate import CandidateProfile, UnmappedBlock
from src.llm.gateway import LLMGateway, LLMGatewayError
from src.prompts.loader import load_prompt
from src.resume.patch import ProfilePatchSet
from src.resume.redact import redact_leftover, redact_text
from src.resume.slots import mapping_targets
from src.utils.logger import get_logger

PROMPT_FILE = "resume/semantic_filler.md"

logger = get_logger("filler")


class SemanticFiller:
    """LLM 填空槽。温度 0。失败 retry 1 次再空补丁。"""

    def __init__(self, gateway: LLMGateway) -> None:
        self.gateway = gateway
        self.prompt = load_prompt(PROMPT_FILE)

    def propose(
        self,
        resume_text: str,
        draft: CandidateProfile,
        leftover_blocks: list[UnmappedBlock],  # leftover：规则解析后尚未入槽的原文块
    ) -> ProfilePatchSet:
        """根据原文和 leftover 提出补丁。不做能力评价。"""
        payload = self._user_payload(resume_text, draft, leftover_blocks)
        messages = [
            {"role": "system", "content": self.prompt.body},
            {"role": "user", "content": payload},
        ]
        try:
            return self._call(messages)
        except (LLMGatewayError, ValueError) as exc:
            logger.warning("semantic filler first attempt failed: %s", exc)
            retry = messages + [
                {
                    "role": "user",
                    "content": (
                        "上次输出无法通过 Schema。请只返回合法 ProfilePatchSet JSON；"
                        "path 必须来自 mapping_targets；尽量让每个 leftover block 都有对应 patch。"
                    ),
                }
            ]
            try:
                return self._call(retry)
            except (LLMGatewayError, ValueError) as exc2:
                logger.warning("semantic filler fallback empty patches: %s", exc2)
                return ProfilePatchSet(patches=[], notes="fallback_empty")

    def _call(self, messages: list[dict[str, str]]) -> ProfilePatchSet:
        response = self.gateway.invoke(messages, temperature=0, json_mode=True)
        raw = response.content.strip()
        if raw.startswith("```"):
            raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        return ProfilePatchSet.model_validate(data)

    def _user_payload(
        self,
        resume_text: str,
        draft: CandidateProfile,
        leftover_blocks: list[UnmappedBlock],
    ) -> str:
        info = draft.basic_info
        return json.dumps(
            {
                "resume_text": redact_text(resume_text, info),
                "draft_profile": _slim_draft(draft),
                "mapping_targets": mapping_targets(draft),
                "leftover_blocks": redact_leftover(leftover_blocks, info),
            },
            ensure_ascii=False,
        )


def _slim_draft(draft: CandidateProfile) -> dict:
    """填槽只需已填业务事实。basic_info 由规则抽出，不送给模型。"""
    data = draft.model_dump(exclude_none=True)
    data.pop("basic_info", None)
    data.pop("unmapped_blocks", None)
    data.pop("extraction_warnings", None)
    data.pop("profile_id", None)
    data.pop("candidate_id", None)
    data.pop("resume_id", None)
    return data


def try_create_filler() -> Optional[SemanticFiller]:
    """环境未配置 LLM 时返回 None，管道跳过填槽。"""
    try:
        from src.llm.gateway import create_gateway

        return SemanticFiller(create_gateway(temperature=0, max_tokens=8192))
    except LLMGatewayError:
        return None
