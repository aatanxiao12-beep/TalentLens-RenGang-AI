"""Chroma 持久化向量库。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import chromadb

from src.rag.chunks import DEFAULT_CHUNKS_PATH, load_chunks
from src.rag.embedding.dashscope import DashScopeEmbeddingClient
from src.rag.exceptions import RagError
from src.rag.models import ChunkRecord, RetrievedSnippet
from src.utils.envfile import load_dotenv
from src.utils.logger import get_logger

logger = get_logger("rag.store")

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHROMA_PATH = _REPO_ROOT / "data" / "rag" / "chroma"
DEFAULT_COLLECTION = "agent_handbook"


def _chroma_path() -> Path:
    load_dotenv()
    raw = (os.getenv("RAG_CHROMA_PATH") or "").strip()
    return Path(raw) if raw else DEFAULT_CHROMA_PATH


def _collection_name() -> str:
    load_dotenv()
    return (os.getenv("RAG_COLLECTION") or DEFAULT_COLLECTION).strip()


def _flatten_metadata(meta: dict[str, Any]) -> dict[str, Any]:
    """Chroma metadata 只接受 str/int/float/bool。"""
    flat: dict[str, Any] = {}
    for key, value in meta.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            flat[key] = value
        elif isinstance(value, list):
            flat[key] = ",".join(str(item) for item in value)
        else:
            flat[key] = str(value)
    return flat


class ChromaHandbookStore:
    """Agent 手册 Chroma 仓储。"""

    def __init__(
        self,
        *,
        persist_path: Path | str | None = None,
        collection_name: str | None = None,
        embedder: DashScopeEmbeddingClient | None = None,
    ) -> None:
        self.persist_path = Path(persist_path) if persist_path else _chroma_path()
        self.collection_name = collection_name or _collection_name()
        self.embedder = embedder or DashScopeEmbeddingClient()
        self.persist_path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_path))
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    @property
    def count(self) -> int:
        return self._collection.count()

    def reset(self) -> None:
        """清空集合并重建。"""
        self._client.delete_collection(self.collection_name)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def index_chunks(
        self,
        chunks: list[ChunkRecord],
        *,
        batch_size: int = 20,
    ) -> int:
        """向量化并写入 Chroma；入库 domain=para（百炼 text_type=document）。"""
        if not chunks:
            raise RagError("无切片可入库")
        total = 0
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            ids = [item.id for item in batch]
            documents = [item.text for item in batch]
            metadatas = [_flatten_metadata(item.metadata) for item in batch]
            logger.info("embedding batch %s-%s / %s", start + 1, start + len(batch), len(chunks))
            embeddings = self.embedder.embed_many(documents, domain="para")
            self._collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            total += len(batch)
        return total

    def query(
        self,
        query_text: str,
        *,
        top_k: int = 2,
        where: dict[str, Any] | None = None,
        exclude_ids: set[str] | None = None,
    ) -> list[RetrievedSnippet]:
        """检索；query 向量化 domain=query（百炼 text_type=query）。"""
        text = (query_text or "").strip()
        if not text:
            return []
        if self.count == 0:
            raise RagError("向量库为空，请先运行 python -m src.rag.build_index")

        query_vec = self.embedder.embed_one(text, domain="query")
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_vec],
            "n_results": min(top_k + len(exclude_ids or ()), max(top_k, self.count)),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        result = self._collection.query(**kwargs)
        ids = (result.get("ids") or [[]])[0]
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        snippets: list[RetrievedSnippet] = []
        for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists, strict=False):
            if exclude_ids and chunk_id in exclude_ids:
                continue
            # cosine distance: 越小越相似；转为相似度分数
            score = 1.0 - float(dist) if dist is not None else 0.0
            snippets.append(
                RetrievedSnippet(
                    chunk_id=chunk_id,
                    text=doc or "",
                    score=score,
                    metadata=dict(meta or {}),
                )
            )
            if len(snippets) >= top_k:
                break
        return snippets


def get_store() -> ChromaHandbookStore:
    """获取默认 Chroma 仓储单例路径配置。"""
    return ChromaHandbookStore()


def build_index_from_file(
    *,
    chunks_path: Path | str | None = None,
    reset: bool = False,
) -> int:
    """从 JSONL 建索引。"""
    path = Path(chunks_path) if chunks_path else DEFAULT_CHUNKS_PATH
    chunks = load_chunks(path)
    store = get_store()
    if reset:
        store.reset()
    count = store.index_chunks(chunks)
    logger.info("indexed %s chunks into %s/%s", count, store.persist_path, store.collection_name)
    return count
