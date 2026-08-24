"""企业知识库 RAG：切片 → 百炼 Embedding → Chroma 检索。"""

from src.rag.exceptions import RagError
from src.rag.retrieve import retrieve_snippets, retrieve_snippets_for_ask, should_retrieve_for_ask

__all__ = ["RagError", "retrieve_snippets", "retrieve_snippets_for_ask", "should_retrieve_for_ask"]
