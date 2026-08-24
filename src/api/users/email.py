"""邮箱格式校验（注册 / 登录共用）。"""

from __future__ import annotations

import re

# 常见邮箱：本地@域名.后缀（后缀至少 2 位字母）
_EMAIL_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9._%+\-]*[a-z0-9])?@[a-z0-9](?:[a-z0-9\-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9\-]*[a-z0-9])?)+$",
    re.IGNORECASE,
)


def normalize_email(value: str) -> str:
    """去空白、转小写并校验格式；非法则抛 ValueError。"""
    email = (value or "").strip().lower()
    if not email or len(email) > 255:
        raise ValueError("邮箱格式不正确")
    if " " in email or ".." in email:
        raise ValueError("邮箱格式不正确")
    if not _EMAIL_RE.fullmatch(email):
        raise ValueError("邮箱格式不正确")
    return email
