"""离线建索引：读取 samples/rag/*.jsonl → 百炼 Embedding → Chroma。"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.rag.chunks import DEFAULT_CHUNKS_PATH
from src.rag.store import build_index_from_file, get_store
from src.utils.logger import get_logger

logger = get_logger("rag.build_index")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="TalentLens RAG 建索引（Chroma + 百炼 qwen3.7-text-embedding）"
    )
    parser.add_argument(
        "--chunks",
        type=Path,
        default=DEFAULT_CHUNKS_PATH,
        help=f"切片 JSONL 路径（默认 {DEFAULT_CHUNKS_PATH}）",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="清空已有 collection 后重建",
    )
    args = parser.parse_args()

    count = build_index_from_file(chunks_path=args.chunks, reset=args.reset)
    store = get_store()
    print(f"OK: indexed {count} chunks → {store.persist_path} [{store.collection_name}]")


if __name__ == "__main__":
    main()
