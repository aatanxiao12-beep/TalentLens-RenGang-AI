"""用户模块：ORM 建表 + UserService 登录会话。"""

from __future__ import annotations

import pytest

from src.api.users.exceptions import AuthError, UserConflictError
from src.api.users.models import AuthSession, User
from src.api.users.service import UserService
from src.api.users.store import create_memory_user_engine, ensure_user_schema


def _service() -> UserService:
    return UserService(
        create_memory_user_engine(),
        jwt_secret="test-jwt-secret-min-32-bytes-ok!",
        expire_hours=2,
    )


def test_orm_tables_exist() -> None:
    engine = create_memory_user_engine()
    ensure_user_schema(engine)
    assert User.__tablename__ == "users"
    assert AuthSession.__tablename__ == "auth_sessions"


def test_create_login_logout_deactivate() -> None:
    users = _service()
    created = users.create_user(
        email="orm@example.com", password="password1", nickname="库"
    )
    assert created.is_active is True
    with pytest.raises(UserConflictError):
        users.create_user(email="orm@example.com", password="password1", nickname="")

    record, token = users.login(email="orm@example.com", password="password1")
    assert record.id == created.id
    assert users.user_from_token(token).email == "orm@example.com"

    users.logout(token)
    with pytest.raises(AuthError):
        users.user_from_token(token)

    _, again = users.login(email="orm@example.com", password="password1")
    users.deactivate(created.id)
    with pytest.raises(AuthError):
        users.user_from_token(again)
    with pytest.raises(AuthError):
        users.login(email="orm@example.com", password="password1")
