"""用户模块 HTTP 入参 / 出参。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.api.users.email import normalize_email


class RegisterBody(BaseModel):
    """创建用户：邮箱做登录名。"""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    nickname: str = Field(default="", max_length=100)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("nickname")
    @classmethod
    def strip_nickname(cls, value: str) -> str:
        return value.strip()


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_email(value)


class UserPublic(BaseModel):
    id: int
    email: str
    nickname: str
    is_active: bool


class TokenPublic(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


class LogoutPublic(BaseModel):
    logged_out: bool = True


class DeactivatePublic(BaseModel):
    deactivated: bool = True


class AuthConfigPublic(BaseModel):
    """登录页可展示的开关（不含密钥）。"""

    dev_login_enabled: bool = False
