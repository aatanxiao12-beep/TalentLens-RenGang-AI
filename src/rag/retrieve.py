"""检索入口：仅服务情景综合阶段；基础面试不检索。不按岗位选库，直接查当前索引。"""

from __future__ import annotations

import os
from typing import Any, Literal

from src.domain.interview import InterviewSession, InterviewStage
from src.rag.exceptions import RagError
from src.rag.models import RetrievedSnippet
from src.rag.store import get_store
from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("rag.retrieve")

RagRole = Literal["scenario_probe"]


def rag_enabled() -> bool:
    load_dotenv()
    raw = (os.getenv("RAG_ENABLED") or "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _top_k() -> int:
    load_dotenv()
    try:
        return max(1, int(os.getenv("RAG_TOP_K") or "2"))
    except ValueError:
        return 2


def _min_score() -> float:
    """余弦相似度下限；低于此值的命中视为未检索到。"""
    load_dotenv()
    try:
        return float(os.getenv("RAG_MIN_SCORE") or "0.3")
    except ValueError:
        return 0.3


def should_retrieve_for_ask(session: InterviewSession) -> bool:
    """仅情景综合首题需要检索；基础阶段与情景追问不检索。"""
    if not rag_enabled():
        return False
    if session.interview_stage is not InterviewStage.SCENARIO:
        return False
    return session.active_scenario is None


def _focus_probe_bits(session: InterviewSession) -> list[str]:
    """已问基础方向的 probe，供情景检索对齐前面覆盖的能力。"""
    bits: list[str] = []
    asked = {(name or "").strip().lower() for name in session.foci_asked if name}
    for task in session.match.interview_tasks:
        key = (task.name or "").strip().lower()
        if key not in asked:
            continue
        probe = (task.probe or "").strip()
        reason = (task.reason or "").strip()
        if probe:
            bits.append(probe[:120])
        elif reason:
            bits.append(reason[:80])
        if len(bits) >= 3:
            break
    return bits


def build_retrieval_query(
    session: InterviewSession,
    *,
    extra_hint: str = "",
    mode: Literal["architecture", "scenario"] = "scenario",
) -> str:
    """按检索模式拼 query；情景模式用已覆盖焦点 + 岗位名。"""
    parts: list[str] = []
    if mode == "architecture":
        parts.extend(
            [
                "Proj-Atlas 项目背景",
                "系统架构",
                "Harness 层",
                "Workflow ReAct Trace",
            ]
        )
        if extra_hint.strip():
            parts.append(extra_hint.strip())
        return " ".join(parts)

    for name in session.foci_asked[:4]:
        if name and name.strip() != "情景综合":
            parts.append(name.strip())
    parts.extend(_focus_probe_bits(session))
    job = session.job
    if job.title:
        parts.append(job.title)
    if job.normalized_title:
        parts.append(job.normalized_title)
    if extra_hint.strip():
        parts.append(extra_hint.strip())
    return " ".join(part for part in parts if part)


def _filter_by_score(snippets: list[dict[str, Any]], *, min_score: float) -> list[dict[str, Any]]:
    kept = [row for row in snippets if float(row.get("score") or 0) >= min_score]
    if snippets and not kept:
        best = max(float(row.get("score") or 0) for row in snippets)
        logger.info("rag hits below min_score=%.2f (best=%.4f), treating as miss", min_score, best)
    return kept


def _tag_role(snippets: list[dict[str, Any]], *, rag_role: RagRole) -> list[dict[str, Any]]:
    for row in snippets:
        row["rag_role"] = rag_role
    return snippets


def retrieve_snippets(
    session: InterviewSession,
    *,
    extra_hint: str = "",
    top_k: int | None = None,
    exclude_ids: set[str] | None = None,
    doc_type: str | None = None,
    mode: Literal["architecture", "scenario"] = "scenario",
    min_score: float | None = None,
) -> list[dict[str, Any]]:
    """检索当前向量库；索引未建立或 RAG 关闭时返回空列表，不阻断面试。"""
    if not rag_enabled():
        return []
    query = build_retrieval_query(session, extra_hint=extra_hint, mode=mode)
    if not query.strip():
        return []

    threshold = min_score if min_score is not None else _min_score()
    where: dict[str, Any] | None = {"doc_type": doc_type} if doc_type else None

    try:
        store = get_store()
        hits = store.query(
            query,
            top_k=top_k or _top_k(),
            where=where,
            exclude_ids=exclude_ids,
        )
    except RagError as exc:
        logger.warning("rag retrieve skipped: %s", exc)
        return []
    except Exception as exc:  # noqa: BLE001 — 检索失败不应拖垮面试
        logger.warning("rag retrieve failed: %s", exc)
        return []

    snippets = [hit.to_ask_context() for hit in hits]
    return _filter_by_score(snippets, min_score=threshold)


def select_scenario_for_session(session: InterviewSession) -> dict[str, Any] | None:
    """
    情景综合开场：选一条 scenario（不足再试 runbook），返回 ask 上下文 dict。
    只在进入阶段时调用一次。
    """
    if not rag_enabled():
        return None

    snippets = _tag_role(
        retrieve_snippets(
            session,
            mode="scenario",
            doc_type="scenario",
            top_k=2,
        ),
        rag_role="scenario_probe",
    )
    if not snippets:
        snippets = _tag_role(
            retrieve_snippets(
                session,
                mode="scenario",
                doc_type="runbook",
                top_k=2,
            ),
            rag_role="scenario_probe",
        )
    if not snippets:
        return None
    chosen = snippets[0]
    logger.info(
        "rag scenario selected focus_asked=%s chunk=%s score=%s",
        session.foci_asked,
        chosen.get("chunk_id"),
        chosen.get("score"),
    )
    return chosen


def retrieve_snippets_for_ask(session: InterviewSession) -> list[dict[str, Any]]:
    """
    出题注入：基础阶段空；情景阶段若已有 active_scenario 则回放该条；
    尚未锁定时（异常路径）再检索一次。
    """
    if session.interview_stage is not InterviewStage.SCENARIO:
        return []
    if session.active_scenario is not None:
        row = {
            "chunk_id": session.active_scenario.chunk_id,
            "scenario_id": session.active_scenario.scenario_id,
            "title": session.active_scenario.title,
            "snippet": session.active_scenario.snippet,
            "expected_point_hints": list(session.active_scenario.expected_point_hints),
            "score": session.active_scenario.score,
            "rag_role": "scenario_probe",
        }
        return [row]
    if not should_retrieve_for_ask(session):
        return []
    chosen = select_scenario_for_session(session)
    return [chosen] if chosen else []


def retrieve_raw(
    query: str,
    *,
    top_k: int | None = None,
    min_score: float | None = None,
) -> list[RetrievedSnippet]:
    """CLI / 调试用的裸检索。"""
    store = get_store()
    hits = store.query(query, top_k=top_k or _top_k())
    threshold = min_score if min_score is not None else _min_score()
    return [hit for hit in hits if hit.score >= threshold]
