"""从 JSONL 加载 RAG 切片。"""

from __future__ import annotations

import json
from pathlib import Path

from src.rag.exceptions import RagError
from src.rag.models import ChunkRecord

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHUNKS_PATH = _REPO_ROOT / "samples" / "rag" / "agent_handbook_chunks.jsonl"


def load_chunks(path: Path | str | None = None) -> list[ChunkRecord]:
    """读取 JSONL，每行 {id, text, metadata}。"""
    file_path = Path(path) if path else DEFAULT_CHUNKS_PATH
    if not file_path.is_file():
        raise RagError(f"切片文件不存在: {file_path}")

    rows: list[ChunkRecord] = []
    for line_no, raw in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RagError(f"JSONL 第 {line_no} 行解析失败: {exc}") from exc
        chunk_id = str(data.get("id") or "").strip()
        text = str(data.get("text") or "").strip()
        if not chunk_id or not text:
            raise RagError(f"JSONL 第 {line_no} 行缺少 id 或 text")
        meta = data.get("metadata")
        if meta is None:
            meta = {}
        if not isinstance(meta, dict):
            raise RagError(f"JSONL 第 {line_no} 行 metadata 必须是对象")
        rows.append(ChunkRecord(id=chunk_id, text=text, metadata=meta))
    if not rows:
        raise RagError(f"切片文件为空: {file_path}")
    return rows
