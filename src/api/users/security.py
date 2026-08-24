"""用户模块：密码哈希与带 jti 的 JWT。"""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from jwt import InvalidTokenError

from src.api.users.exceptions import AuthError

_PBKDF2_ITERATIONS = 200_000
_JWT_ALG = "HS256"


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, digest_hex = stored.split("$", 3)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    try:
        iterations = int(iters)
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(digest.hex(), digest_hex)


def encode_access_token(
    *,
    user_id: int,
    email: str,
    jti: str,
    secret: str,
    expire_hours: int,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(hours=expire_hours),
    }
    return jwt.encode(payload, secret, algorithm=_JWT_ALG)


def decode_access_token(token: str, *, secret: str) -> tuple[int, str, str]:
    """返回 (user_id, email, jti)。"""
    try:
        payload = jwt.decode(token, secret, algorithms=[_JWT_ALG])
    except InvalidTokenError as exc:
        raise AuthError("登录已失效，请重新登录") from exc
    sub = payload.get("sub")
    email = payload.get("email")
    jti = payload.get("jti")
    if not sub or not email or not jti:
        raise AuthError("登录已失效，请重新登录")
    try:
        return int(sub), str(email), str(jti)
    except (TypeError, ValueError) as exc:
        raise AuthError("登录已失效，请重新登录") from exc
