"""邮箱格式校验。"""

from __future__ import annotations

import pytest

from src.api.users.email import normalize_email


@pytest.mark.parametrize(
    "raw",
    [
        "ada@example.com",
        "Ada@Example.com",
        "user.name+tag@mail.co.uk",
    ],
)
def test_normalize_email_accepts_valid(raw: str) -> None:
    assert "@" in normalize_email(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not-an-email",
        "a@b",
        "missing-at.com",
        "@example.com",
        "user@",
        "user@.com",
        "user..name@example.com",
        "user @example.com",
    ],
)
def test_normalize_email_rejects_invalid(raw: str) -> None:
    with pytest.raises(ValueError, match="邮箱格式不正确"):
        normalize_email(raw)
