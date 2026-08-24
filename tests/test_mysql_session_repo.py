"""HTTP 持久化：无 MySQL 时降级 SQLite；payload 能还原。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.data.http_engine import http_store_kind
from src.api.data.mysql_engine import MysqlConfigError, mysql_engine_from_settings
from src.api.data.mysql_session_repo import _payload_to_session
from src.api.settings import ApiSettings
from src.interview.agent import InterviewAgent
from tests.fakes import ScriptedGateway


@pytest.fixture
def block_dotenv(monkeypatch):
    """避免本机 .env 里的 MYSQL_PASSWORD 干扰降级测试。"""
    noop = lambda path=None: None
    monkeypatch.setattr("src.api.data.http_engine.load_dotenv", noop)
    monkeypatch.setattr("src.api.data.mysql_config.load_dotenv", noop)
    monkeypatch.setattr("src.api.security.load_dotenv", noop)


def test_create_app_without_mysql_uses_sqlite(block_dotenv, monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("MYSQL_PASSWORD", raising=False)
    db_file = tmp_path / "http.sqlite3"
    monkeypatch.setenv("HTTP_SQLITE_PATH", str(db_file))
    app = create_app(
        agent=InterviewAgent(ScriptedGateway()),
        settings=ApiSettings(),
    )
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert db_file.is_file()


def test_mysql_engine_requires_password(block_dotenv, monkeypatch) -> None:
    monkeypatch.delenv("MYSQL_PASSWORD", raising=False)
    with pytest.raises(MysqlConfigError):
        mysql_engine_from_settings(ApiSettings())


def test_payload_roundtrip(candidate, job, match) -> None:
    from src.domain.interview import create_interview_session

    session = create_interview_session(candidate, job, match)
    raw = session.model_dump(mode="json")
    loaded = _payload_to_session(session.session_id, raw)
    assert loaded.session_id == session.session_id
    assert loaded.candidate.basic_info == session.candidate.basic_info


def test_sqlite_session_repo_roundtrip(
    block_dotenv, candidate, job, match, monkeypatch, tmp_path
) -> None:
    from src.api.data.http_engine import http_engine_from_settings
    from src.api.data.mysql_session_repo import MysqlSessionRepository
    from src.domain.interview import create_interview_session

    monkeypatch.delenv("MYSQL_PASSWORD", raising=False)
    monkeypatch.setenv("HTTP_SQLITE_PATH", str(tmp_path / "sessions.sqlite3"))
    engine = http_engine_from_settings(ApiSettings())
    assert http_store_kind(engine) == "sqlite"
    repo = MysqlSessionRepository(engine)
    session = create_interview_session(candidate, job, match)
    repo.save(session, user_id=42)
    loaded = repo.get(session.session_id, user_id=42)
    assert loaded.session_id == session.session_id
    assert repo.exists(session.session_id, user_id=42)
    assert len(repo.list_by_user(user_id=42)) == 1
