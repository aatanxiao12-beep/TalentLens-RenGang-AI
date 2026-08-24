"""HTTP 测试：注册一个用户并挂上 Bearer。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def login_client(
    client: TestClient,
    *,
    email: str = "tester@example.com",
    password: str = "password1",
    nickname: str = "测",
) -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "nickname": nickname},
    )
    if response.status_code == 409:
        response = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    client.headers["Authorization"] = f"Bearer {data['access_token']}"
    return data
