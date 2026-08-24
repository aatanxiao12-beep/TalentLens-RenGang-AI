"""P0 面试 HTTP：假 Gateway + 临时目录会话 + 内存解析稿。"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from src.api.app import create_app
from src.api.data.parse_draft_repo import MemoryParseDraftRepository
from src.api.data.session_repo import JsonFileSessionRepository
from src.api.settings import ApiSettings
from src.interview.agent import InterviewAgent
from src.interview.context import MAX_ANSWER_TOKENS
from tests.fakes import ScriptedGateway
from tests.http_auth import login_client
from tests.http_drafts import seed_start_ids


@pytest.fixture
def drafts() -> MemoryParseDraftRepository:
    return MemoryParseDraftRepository()


@pytest.fixture
def client(tmp_path: Path, drafts: MemoryParseDraftRepository) -> TestClient:
    agent = InterviewAgent(ScriptedGateway())
    repo = JsonFileSessionRepository(tmp_path)
    test_client = TestClient(create_app(agent=agent, repo=repo, parse_drafts=drafts))
    login_client(test_client)
    return test_client


def _start_payload(drafts, candidate, job, match) -> dict:
    return seed_start_ids(drafts, candidate, job, match)


def _ok(response: Response) -> dict:
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 200
    assert body["message"] == "ok"
    return body["data"]


def _err(response: Response, status: int) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == status
    assert body["data"] is None
    assert body["message"]
    return body


def test_health(client: TestClient) -> None:
    data = _ok(client.get("/health"))
    assert data["status"] == "ok"


def test_start_and_get(client: TestClient, drafts, candidate, job, match) -> None:
    body = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    assert body["status"] == "in_progress"
    assert body["awaiting_answer"] is True
    assert body["current_question"]
    assert body["expected_points"]
    assert body["current_focus_name"] == "Kubernetes"
    assert body["turns"] == []
    assert "history" not in body
    assert "candidate" not in body

    fetched = _ok(client.get(f"/api/interviews/{body['session_id']}"))
    assert fetched["session_id"] == body["session_id"]
    assert fetched["current_question"] == body["current_question"]


def test_answer_returns_grade_and_next_question(client: TestClient, drafts, candidate, job, match) -> None:
    session_id = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))[
        "session_id"
    ]
    body = _ok(
        client.post(
            f"/api/interviews/{session_id}/answers",
            json={"answer": "我用 K8s 做过滚动发布，按批次切流量。"},
        )
    )
    assert body["last_grade"] == "clear"
    assert body["last_grade_label"] == "良好"
    assert body["awaiting_answer"] is True
    assert body["completed_rounds"] == 1
    assert body["question_count"] == 2
    assert len(body["turns"]) == 1
    assert body["turns"][0]["round"] == 1
    assert body["turns"][0]["question"]
    assert "滚动发布" in body["turns"][0]["answer"]


def test_too_long_answer_does_not_advance(client: TestClient, drafts, candidate, job, match) -> None:
    started = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    session_id = started["session_id"]
    question = started["current_question"]
    _err(
        client.post(
            f"/api/interviews/{session_id}/answers",
            json={"answer": "测" * (MAX_ANSWER_TOKENS + 1)},
        ),
        400,
    )
    again = _ok(client.get(f"/api/interviews/{session_id}"))
    assert again["current_question"] == question
    assert again["last_grade"] is None


def test_missing_session_404(client: TestClient) -> None:
    _err(client.get("/api/interviews/deadbeefcafe"), 404)


def test_start_unknown_draft_404(client: TestClient) -> None:
    _err(
        client.post(
            "/api/interviews",
            json={"resume_id": "nope1", "job_id": "nope2", "match_id": "nope3"},
        ),
        404,
    )


def test_end_and_report(client: TestClient, drafts, candidate, job, match) -> None:
    session_id = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))[
        "session_id"
    ]
    _err(client.post(f"/api/interviews/{session_id}/report"), 409)
    ended = _ok(client.post(f"/api/interviews/{session_id}/end"))
    assert ended["status"] == "completed"
    _err(client.get(f"/api/interviews/{session_id}/report"), 404)
    body = _ok(client.post(f"/api/interviews/{session_id}/report"))
    assert body["match_grade"] == "clear"
    assert body["match_grade_label"] == "良好"
    assert body["summary"]
    assert body["radar"]
    again = _ok(client.post(f"/api/interviews/{session_id}/report"))
    assert again["summary"] == body["summary"]
    cached = _ok(client.get(f"/api/interviews/{session_id}/report"))
    assert cached["summary"] == body["summary"]


def test_start_uses_settings_duration_when_omitted(
    tmp_path: Path, candidate, job, match
) -> None:
    settings = ApiSettings(max_duration_minutes=22, wrap_up_threshold_minutes=18)
    drafts = MemoryParseDraftRepository()
    repo = JsonFileSessionRepository(tmp_path)
    client = TestClient(
        create_app(
            agent=InterviewAgent(ScriptedGateway()),
            repo=repo,
            parse_drafts=drafts,
            settings=settings,
        )
    )
    login_client(client)
    session_id = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))[
        "session_id"
    ]
    stored = repo.get(session_id, user_id=1)
    assert stored.max_duration_minutes == 22
    assert stored.wrap_up_threshold_minutes == 18


def test_start_body_duration_overrides_settings(
    tmp_path: Path, candidate, job, match
) -> None:
    settings = ApiSettings(max_duration_minutes=22, wrap_up_threshold_minutes=18)
    drafts = MemoryParseDraftRepository()
    repo = JsonFileSessionRepository(tmp_path)
    client = TestClient(
        create_app(
            agent=InterviewAgent(ScriptedGateway()),
            repo=repo,
            parse_drafts=drafts,
            settings=settings,
        )
    )
    login_client(client)
    payload = _start_payload(drafts, candidate, job, match)
    payload["max_duration_minutes"] = 50
    payload["wrap_up_threshold_minutes"] = 45
    session_id = _ok(client.post("/api/interviews", json=payload))["session_id"]
    stored = repo.get(session_id, user_id=1)
    assert stored.max_duration_minutes == 50
    assert stored.wrap_up_threshold_minutes == 45


def test_answer_completed_conflict(client: TestClient, drafts, candidate, job, match) -> None:
    session_id = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))[
        "session_id"
    ]
    _ok(client.post(f"/api/interviews/{session_id}/end"))
    _err(
        client.post(
            f"/api/interviews/{session_id}/answers",
            json={"answer": "再答一次"},
        ),
        409,
    )


def test_start_match_mismatch_409(client: TestClient, drafts, candidate, job, match) -> None:
    ids = seed_start_ids(drafts, candidate, job, match)
    other_resume = drafts.save_resume(candidate, user_id=1)
    ids["resume_id"] = other_resume
    _err(client.post("/api/interviews", json=ids), 409)


def test_list_empty_then_own_sessions(client: TestClient, drafts, candidate, job, match) -> None:
    assert _ok(client.get("/api/interviews")) == []
    first = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    second = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    items = _ok(client.get("/api/interviews"))
    assert [row["session_id"] for row in items] == [second["session_id"], first["session_id"]]
    assert items[0]["status"] == "in_progress"
    assert items[0]["job_title"] == "Java开发工程师"
    assert items[0]["candidate_name"] == "张三"
    assert items[0]["question_count"] == 1
    assert "history" not in items[0]
    assert "candidate" not in items[0]


def test_list_status_filter(client: TestClient, drafts, candidate, job, match) -> None:
    live = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    done = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    _ok(client.post(f"/api/interviews/{done['session_id']}/end"))
    running = _ok(client.get("/api/interviews", params={"status": "in_progress"}))
    finished = _ok(client.get("/api/interviews", params={"status": "completed"}))
    assert [row["session_id"] for row in running] == [live["session_id"]]
    assert [row["session_id"] for row in finished] == [done["session_id"]]
    _err(client.get("/api/interviews", params={"status": "unknown"}), 422)


def test_list_hides_others_sessions(
    tmp_path: Path, drafts, candidate, job, match
) -> None:
    repo = JsonFileSessionRepository(tmp_path)
    client = TestClient(
        create_app(
            agent=InterviewAgent(ScriptedGateway()),
            repo=repo,
            parse_drafts=drafts,
        )
    )
    login_client(client, email="owner@example.com")
    started = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    login_client(client, email="other@example.com")
    assert _ok(client.get("/api/interviews")) == []
    _err(client.get(f"/api/interviews/{started['session_id']}"), 404)


def test_discard_deletes_session(client: TestClient, drafts, candidate, job, match) -> None:
    started = _ok(client.post("/api/interviews", json=_start_payload(drafts, candidate, job, match)))
    session_id = started["session_id"]
    assert client.delete(f"/api/interviews/{session_id}").status_code == 200
    _err(client.get(f"/api/interviews/{session_id}"), 404)
    listed = _ok(client.get("/api/interviews"))
    assert session_id not in [row["session_id"] for row in listed]
