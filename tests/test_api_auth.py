"""HTTP 多用户：注册 / 登录 / 按 user_id 隔离。"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from httpx import Response

from src.api.app import create_app
from src.api.data.parse_draft_repo import MemoryParseDraftRepository
from src.api.data.session_repo import JsonFileSessionRepository
from src.interview.agent import InterviewAgent
from tests.fakes import ScriptedGateway
from tests.http_auth import login_client
from tests.http_drafts import seed_start_ids


def _app(tmp_path: Path, drafts: MemoryParseDraftRepository | None = None) -> TestClient:
    return TestClient(
        create_app(
            agent=InterviewAgent(ScriptedGateway()),
            repo=JsonFileSessionRepository(tmp_path),
            parse_drafts=drafts or MemoryParseDraftRepository(),
        )
    )


def _ok(response: Response) -> dict:
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 200
    return body["data"]


def _err(response: Response, status: int) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == status
    assert body["data"] is None
    return body


def test_health_without_login(tmp_path: Path) -> None:
    data = _ok(_app(tmp_path).get("/health"))
    assert data["status"] == "ok"


def test_protected_route_requires_login(tmp_path: Path) -> None:
    _err(_app(tmp_path).get("/api/auth/me"), 401)
    _err(_app(tmp_path).get("/api/jobs/abc"), 401)
    _err(_app(tmp_path).get("/api/interviews"), 401)


def test_register_login_me(tmp_path: Path) -> None:
    client = _app(tmp_path)
    data = _ok(
        client.post(
            "/api/auth/register",
            json={"email": "Ada@Example.com", "password": "password1", "nickname": " 阿达 "},
        )
    )
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "ada@example.com"
    assert data["user"]["nickname"] == "阿达"
    client.headers["Authorization"] = f"Bearer {data['access_token']}"
    me = _ok(client.get("/api/auth/me"))
    assert me["id"] == data["user"]["id"]
    assert me["email"] == "ada@example.com"

    again = _ok(
        client.post("/api/auth/login", json={"email": "ada@example.com", "password": "password1"})
    )
    assert again["user"]["id"] == data["user"]["id"]


def test_register_duplicate_email_409(tmp_path: Path) -> None:
    client = _app(tmp_path)
    login_client(client, email="dup@example.com")
    _err(
        client.post(
            "/api/auth/register",
            json={"email": "dup@example.com", "password": "password1"},
        ),
        409,
    )


def test_login_wrong_password_401(tmp_path: Path) -> None:
    client = _app(tmp_path)
    login_client(client, email="pw@example.com")
    _err(
        client.post("/api/auth/login", json={"email": "pw@example.com", "password": "wrongpass"}),
        401,
    )


def test_invalid_token_401(tmp_path: Path) -> None:
    client = _app(tmp_path)
    client.headers["Authorization"] = "Bearer not-a-jwt"
    _err(client.get("/api/auth/me"), 401)


def test_cannot_read_others_job(tmp_path: Path) -> None:
    drafts = MemoryParseDraftRepository()
    client = _app(tmp_path, drafts)
    login_client(client, email="owner@example.com")
    job = _ok(
        client.post(
            "/api/jobs",
            json={"title": "Java开发工程师", "description": "负责 K8s 上的 Java 服务。"},
        )
    )
    login_client(client, email="other@example.com")
    _err(client.get(f"/api/jobs/{job['job_id']}"), 404)


def test_create_user_then_login(tmp_path: Path) -> None:
    client = _app(tmp_path)
    created = _ok(
        client.post(
            "/api/users",
            json={"email": "new@example.com", "password": "password1", "nickname": "新用户"},
        )
    )
    assert created["email"] == "new@example.com"
    assert created["is_active"] is True
    _err(client.get("/api/users/me"), 401)
    data = _ok(
        client.post("/api/auth/login", json={"email": "new@example.com", "password": "password1"})
    )
    client.headers["Authorization"] = f"Bearer {data['access_token']}"
    me = _ok(client.get("/api/users/me"))
    assert me["id"] == created["id"]


def test_logout_revokes_current_token_only(tmp_path: Path) -> None:
    client = _app(tmp_path)
    first = _ok(
        client.post(
            "/api/auth/register",
            json={"email": "out@example.com", "password": "password1"},
        )
    )
    second = _ok(
        client.post("/api/auth/login", json={"email": "out@example.com", "password": "password1"})
    )
    client.headers["Authorization"] = f"Bearer {first['access_token']}"
    _ok(client.post("/api/auth/logout"))
    _err(client.get("/api/auth/me"), 401)
    client.headers["Authorization"] = f"Bearer {second['access_token']}"
    me = _ok(client.get("/api/auth/me"))
    assert me["email"] == "out@example.com"


def test_deactivate_revokes_all_and_blocks_login(tmp_path: Path) -> None:
    client = _app(tmp_path)
    data = login_client(client, email="gone@example.com")
    token = data["access_token"]
    _ok(client.delete("/api/users/me"))
    _err(client.get("/api/auth/me"), 401)
    _err(
        client.post("/api/auth/login", json={"email": "gone@example.com", "password": "password1"}),
        401,
    )
    client.headers["Authorization"] = f"Bearer {token}"
    _err(client.get("/api/users/me"), 401)
    _err(
        client.post(
            "/api/auth/register",
            json={"email": "gone@example.com", "password": "password1"},
        ),
        409,
    )


def test_register_rejects_invalid_email(tmp_path: Path) -> None:
    client = _app(tmp_path)
    _err(
        client.post(
            "/api/auth/register",
            json={"email": "not-email", "password": "password1"},
        ),
        422,
    )
    _err(
        client.post(
            "/api/auth/register",
            json={"email": "a@b", "password": "password1"},
        ),
        422,
    )


def test_auth_config_dev_disabled_by_default(tmp_path: Path) -> None:
    client = _app(tmp_path)
    cfg = _ok(client.get("/api/auth/config"))
    assert cfg["dev_login_enabled"] is False
    _err(client.post("/api/auth/dev-login"), 401)


def test_dev_login_when_enabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEV_AUTH_ENABLED", "true")
    client = _app(tmp_path)
    cfg = _ok(client.get("/api/auth/config"))
    assert cfg["dev_login_enabled"] is True
    first = _ok(client.post("/api/auth/dev-login"))
    assert first["user"]["email"] == "developer@talentlens.local"
    assert first["user"]["nickname"] == "开发者"
    second = _ok(client.post("/api/auth/dev-login"))
    assert second["user"]["id"] == first["user"]["id"]


def test_cannot_read_others_interview(tmp_path: Path, candidate, job, match) -> None:
    drafts = MemoryParseDraftRepository()
    client = _app(tmp_path, drafts)
    owner = login_client(client, email="owner@example.com")
    payload = seed_start_ids(drafts, candidate, job, match, user_id=owner["user"]["id"])
    started = _ok(client.post("/api/interviews", json=payload))
    login_client(client, email="other@example.com")
    _err(client.get(f"/api/interviews/{started['session_id']}"), 404)
