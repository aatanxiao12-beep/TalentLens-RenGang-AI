"""POST /api/asr 整段语音转写。"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.data.parse_draft_repo import MemoryParseDraftRepository
from src.api.data.session_repo import JsonFileSessionRepository
from src.interview.agent import InterviewAgent
from src.speech.asr import AsrError
from tests.fakes import ScriptedGateway
from tests.http_auth import login_client


@pytest.fixture
def client(tmp_path) -> TestClient:
    agent = InterviewAgent(ScriptedGateway())
    repo = JsonFileSessionRepository(tmp_path)
    test_client = TestClient(
        create_app(agent=agent, repo=repo, parse_drafts=MemoryParseDraftRepository())
    )
    login_client(test_client)
    return test_client


def test_asr_rejects_empty(client: TestClient) -> None:
    response = client.post("/api/asr", files={"file": ("a.webm", b"", "audio/webm")})
    assert response.status_code == 400


def test_asr_rejects_unsupported_suffix(client: TestClient) -> None:
    response = client.post("/api/asr", files={"file": ("a.txt", b"data", "text/plain")})
    assert response.status_code == 400


@patch("src.api.controllers.asr.transcribe_audio", new_callable=AsyncMock)
def test_asr_returns_text(mock_transcribe: AsyncMock, client: TestClient) -> None:
    mock_transcribe.return_value = "我用 Redis 做过缓存"
    response = client.post(
        "/api/asr",
        files={"file": ("speech.webm", b"fake-audio", "audio/webm")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 200
    assert body["data"]["text"] == "我用 Redis 做过缓存"


@patch("src.api.controllers.asr.transcribe_audio", new_callable=AsyncMock)
def test_asr_upstream_error(mock_transcribe: AsyncMock, client: TestClient) -> None:
    mock_transcribe.side_effect = AsrError("语音识别失败")
    response = client.post(
        "/api/asr",
        files={"file": ("speech.webm", b"fake-audio", "audio/webm")},
    )
    assert response.status_code == 502
