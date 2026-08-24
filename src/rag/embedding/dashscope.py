"""阿里百炼 qwen3.7-text-embedding（DashScope HTTP）。"""

from __future__ import annotations

import json
import os
from typing import Literal

import httpx

from src.rag.exceptions import RagError
from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("rag.embedding.dashscope")

# 入库 / 检索对应百炼 text_type（替代原讯飞 domain=para/query）
EmbeddingDomain = Literal["query", "para"]
_DEFAULT_URL = (
    "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
)
_DEFAULT_MODEL = "qwen3.7-text-embedding"
_DEFAULT_DIMENSION = 1024
_MAX_BATCH = 20
_MAX_CHARS = 30000


def _load_settings() -> tuple[str, str, str, int]:
    """从环境读取默认配置；缺 key 时返回空字符串，由客户端构造时再报错。"""
    load_dotenv()
    api_key = (
        os.getenv("DASHSCOPE_API_KEY")
        or os.getenv("BAILIAN_API_KEY")
        or os.getenv("RAG_EMBEDDING_API_KEY")
        or ""
    ).strip()
    url = (os.getenv("DASHSCOPE_EMBEDDING_URL") or _DEFAULT_URL).strip()
    model = (os.getenv("RAG_EMBEDDING_MODEL") or _DEFAULT_MODEL).strip()
    dimension = int(os.getenv("RAG_EMBEDDING_DIMENSION") or str(_DEFAULT_DIMENSION))
    return api_key, url, model, dimension


def _text_type(domain: EmbeddingDomain) -> str:
    return "query" if domain == "query" else "document"


def _truncate(text: str) -> str:
    raw = (text or "").strip()
    if len(raw) <= _MAX_CHARS:
        return raw
    return raw[:_MAX_CHARS]


class DashScopeEmbeddingClient:
    """百炼文本向量；入库 domain=para→document，检索 domain=query→query。"""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        dimension: int | None = None,
        timeout: float | None = None,
    ) -> None:
        cfg_key, cfg_url, cfg_model, cfg_dim = _load_settings()
        self.api_key = (api_key if api_key is not None else cfg_key).strip()
        self.base_url = (base_url or cfg_url).rstrip("/")
        self.model = model or cfg_model
        self.dimension = dimension if dimension is not None else cfg_dim
        self.timeout = timeout or float(os.getenv("DASHSCOPE_EMBEDDING_TIMEOUT") or "60")
        if not self.api_key:
            raise RagError("未配置 DASHSCOPE_API_KEY（阿里百炼 API Key）")

    def embed_one(self, text: str, *, domain: EmbeddingDomain = "para") -> list[float]:
        return self.embed_many([text], domain=domain)[0]

    def embed_many(
        self,
        texts: list[str],
        *,
        domain: EmbeddingDomain = "para",
    ) -> list[list[float]]:
        cleaned = [_truncate(t) for t in texts]
        if not cleaned:
            return []
        out: list[list[float]] = []
        for start in range(0, len(cleaned), _MAX_BATCH):
            batch = cleaned[start : start + _MAX_BATCH]
            out.extend(self._embed_batch(batch, domain=domain))
        return out

    def _embed_batch(self, texts: list[str], *, domain: EmbeddingDomain) -> list[list[float]]:
        body = {
            "model": self.model,
            "input": {"texts": texts},
            "parameters": {
                "text_type": _text_type(domain),
                "dimension": self.dimension,
            },
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(self.base_url, headers=headers, json=body)
                data = response.json()
        except httpx.HTTPError as exc:
            raise RagError(f"百炼 Embedding HTTP 失败: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise RagError("百炼 Embedding 响应非 JSON") from exc

        err_code = data.get("code")
        if err_code:
            message = data.get("message") or data.get("msg") or "unknown"
            raise RagError(f"百炼 Embedding 错误 code={err_code} message={message}")
        if response.status_code >= 400:
            raise RagError(
                f"百炼 Embedding HTTP {response.status_code}: {response.text[:500]}"
            )

        embeddings = ((data.get("output") or {}).get("embeddings")) or []
        if not embeddings:
            raise RagError("百炼 Embedding 响应缺少 output.embeddings")

        ordered = sorted(embeddings, key=lambda row: int(row.get("text_index", 0)))
        vectors: list[list[float]] = []
        for row in ordered:
            vec = row.get("embedding")
            if not isinstance(vec, list) or not vec:
                raise RagError("百炼 Embedding 返回空向量")
            vectors.append([float(x) for x in vec])
        if len(vectors) != len(texts):
            raise RagError(
                f"百炼 Embedding 条数不匹配: 期望 {len(texts)} 实际 {len(vectors)}"
            )
        return vectors
