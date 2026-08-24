"""HTTP 启动期密钥。密码与 JWT 编解码在 src.api.users.security。"""

from __future__ import annotations

import os

from src.api.settings import ApiSettings
from src.api.users.exceptions import AuthError
from src.utils.envfile import load_dotenv

__all__ = ["AuthConfigError", "AuthError", "DEFAULT_JWT_SECRET", "resolve_jwt_secret"]

# 开源本地开箱默认；部署生产请在 .env 换成随机长串
DEFAULT_JWT_SECRET = (
    "rAxZITuwIx-5Zd1xbz8Y630UZMxAevBMXCLtgsR2-OYQHE35deJVHo5fpfZgtbCL"
)


class AuthConfigError(Exception):
    """未配置 JWT_SECRET，HTTP 不能签发登录令牌。"""


def resolve_jwt_secret(settings: ApiSettings, *, test_mode: bool) -> str:
    """优先 toml / .env；测试注入仓储时用占位；否则用仓库默认。"""
    configured = (settings.jwt_secret or "").strip()
    if configured:
        return configured
    load_dotenv()
    env = (os.getenv("JWT_SECRET") or "").strip()
    if env:
        return env
    if test_mode:
        return "test-jwt-secret-min-32-bytes-ok!"
    return DEFAULT_JWT_SECRET
