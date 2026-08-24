"""开发者模式：一键创建/登录固定开发账号。仅 DEV_AUTH_ENABLED 时可用。"""

from __future__ import annotations

import os

from src.api.users.exceptions import AuthError, UserConflictError
from src.api.users.records import UserRecord
from src.api.users.service import UserService
from src.utils.envfile import load_dotenv

DEV_EMAIL = "developer@talentlens.local"
DEFAULT_DEV_PASSWORD = "TalentLensDev1!"
DEV_NICKNAME = "开发者"


def dev_auth_enabled() -> bool:
    load_dotenv()
    raw = (os.getenv("DEV_AUTH_ENABLED") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def dev_password() -> str:
    load_dotenv()
    return (os.getenv("DEV_AUTH_PASSWORD") or DEFAULT_DEV_PASSWORD).strip()


def perform_dev_login(users: UserService) -> tuple[UserRecord, str]:
    """获取或创建开发者账户并签发令牌。"""
    if not dev_auth_enabled():
        raise AuthError("开发者模式未开启")
    email = DEV_EMAIL
    password = dev_password()
    try:
        return users.login(email=email, password=password)
    except AuthError:
        pass
    try:
        return users.create_and_login(email=email, password=password, nickname=DEV_NICKNAME)
    except UserConflictError:
        return users.login(email=email, password=password)
