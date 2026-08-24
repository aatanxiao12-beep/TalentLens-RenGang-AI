"""RAG 切片、检索门控与百炼 Embedding 单测（不调用真实 API）。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from src.domain.interview import InterviewIntent, InterviewStage, create_interview_session
from src.rag.chunks import load_chunks
from src.rag.embedding.dashscope import DashScopeEmbeddingClient
from src.rag.models import RetrievedSnippet
from src.rag.retrieve import (
    _filter_by_score,
    build_retrieval_query,
    retrieve_snippets,
    retrieve_snippets_for_ask,
    should_retrieve_for_ask,
)
from src.rag.store import ChromaHandbookStore


def test_load_chunks_count():
    rows = load_chunks()
    assert len(rows) >= 10
    assert all(row.id and row.text for row in rows)


def test_filter_by_score_drops_low_hits():
    rows = [
        {"chunk_id": "a", "score": 0.25},
        {"chunk_id": "b", "score": 0.35},
    ]
    kept = _filter_by_score(rows, min_score=0.3)
    assert [row["chunk_id"] for row in kept] == ["b"]


def test_build_retrieval_query_scenario_not_forced_atlas(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    session.foci_asked = [match.interview_tasks[0].name]
    query = build_retrieval_query(session, mode="scenario")
    assert "Proj-Atlas 项目背景" not in query
    assert match.interview_tasks[0].name in query


def test_build_retrieval_query_architecture_mode(candidate, job, match) -> None:
    session = create_interview_session(candidate, job, match)
    query = build_retrieval_query(session, mode="architecture")
    assert "Proj-Atlas" in query
    assert "系统架构" in query


def test_should_retrieve_only_scenario_without_active(candidate, job, match):
    session = create_interview_session(candidate, job, match)
    session.interview_stage = InterviewStage.BASIC
    session.intent = InterviewIntent.OPEN
    assert should_retrieve_for_ask(session) is False
    session.interview_stage = InterviewStage.SCENARIO
    session.active_scenario = None
    assert should_retrieve_for_ask(session) is True


@patch("src.rag.retrieve.retrieve_snippets")
def test_retrieve_snippets_for_ask_basic_empty(mock_retrieve, candidate, job, match):
    session = create_interview_session(candidate, job, match)
    session.interview_stage = InterviewStage.BASIC
    session.intent = InterviewIntent.SWITCH
    assert retrieve_snippets_for_ask(session) == []
    mock_retrieve.assert_not_called()


@patch("src.rag.retrieve.get_store")
def test_retrieve_snippets_applies_min_score(mock_get_store, candidate, job, match):
    hit_high = RetrievedSnippet(chunk_id="a", text="x", score=0.5, metadata={})
    hit_low = RetrievedSnippet(chunk_id="b", text="y", score=0.1, metadata={})
    mock_get_store.return_value.query.return_value = [hit_high, hit_low]
    session = create_interview_session(candidate, job, match)
    session.current_focus_name = "ReAct"
    out = retrieve_snippets(session, min_score=0.3)
    assert len(out) == 1
    assert out[0]["chunk_id"] == "a"


def test_chroma_index_and_query(tmp_path: Path):
    chunks = load_chunks()[:3]
    fake_vec = [0.01] * 1024

    embedder = MagicMock()
    embedder.embed_many.return_value = [fake_vec for _ in chunks]
    embedder.embed_one.return_value = fake_vec

    store = ChromaHandbookStore(
        persist_path=tmp_path / "chroma",
        collection_name="test_handbook",
        embedder=embedder,
    )
    store.reset()
    count = store.index_chunks(chunks)
    assert count == 3
    assert store.count == 3

    hits = store.query("工作流 resume 问答节点", top_k=2)
    assert len(hits) <= 2
    assert all(isinstance(h, RetrievedSnippet) for h in hits)


@patch("src.rag.embedding.dashscope.httpx.Client")
def test_dashscope_embed_one_parses_response(mock_client_cls):
    payload = {
        "output": {
            "embeddings": [
                {"text_index": 0, "embedding": [0.1, 0.2, 0.3]},
            ]
        },
        "request_id": "req-1",
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = payload
    mock_resp.text = ""
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.return_value = mock_resp
    mock_client_cls.return_value = mock_client

    client = DashScopeEmbeddingClient(
        api_key="sk-test",
        base_url="https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
        model="qwen3.7-text-embedding",
        dimension=3,
    )
    out = client.embed_one("测试文本", domain="query")
    assert out == [0.1, 0.2, 0.3]
    posted = mock_client.post.call_args
    assert posted.kwargs["json"]["parameters"]["text_type"] == "query"
    assert posted.kwargs["json"]["model"] == "qwen3.7-text-embedding"


@patch("src.rag.embedding.dashscope.httpx.Client")
def test_dashscope_embed_para_uses_document(mock_client_cls):
    payload = {
        "output": {
            "embeddings": [
                {"text_index": 0, "embedding": [0.5]},
                {"text_index": 1, "embedding": [0.6]},
            ]
        }
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = payload
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.return_value = mock_resp
    mock_client_cls.return_value = mock_client

    client = DashScopeEmbeddingClient(api_key="sk-test", dimension=1)
    out = client.embed_many(["a", "b"], domain="para")
    assert out == [[0.5], [0.6]]
    assert mock_client.post.call_args.kwargs["json"]["parameters"]["text_type"] == "document"
