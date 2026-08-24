"""RAG 切片记录。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ChunkRecord:
    """一条可入库的知识切片。"""

    id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievedSnippet:
    """检索命中片段，供出题模型参考。"""

    chunk_id: str
    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_ask_context(self, *, max_chars: int = 600) -> dict[str, Any]:
        """压缩为 ask 节点可注入的 JSON 字段。"""
        body = self.text.strip()
        if len(body) > max_chars:
            body = body[: max_chars - 1] + "…"
        meta = self.metadata
        hints = meta.get("expected_point_hints") or meta.get("expected_points") or []
        if isinstance(hints, str):
            hints = [h.strip() for h in hints.split(",") if h.strip()]
        return {
            "chunk_id": self.chunk_id,
            "scenario_id": meta.get("scenario_id") or None,
            "doc_type": meta.get("doc_type") or None,
            "title": meta.get("title"),
            "snippet": body,
            "expected_point_hints": list(hints) if isinstance(hints, list) else [],
            "score": round(self.score, 4),
        }
