"""用户 HTTP：创建、登录、退出、注销、当前用户。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_current_token, get_users
from src.api.result import ApiResult
from src.api.users.dev_auth import dev_auth_enabled, perform_dev_login
from src.api.users.exceptions import AuthError
from src.api.users.records import UserRecord
from src.api.users.schemas import (
    AuthConfigPublic,
    DeactivatePublic,
    LoginBody,
    LogoutPublic,
    RegisterBody,
    TokenPublic,
    UserPublic,
)
from src.api.users.service import UserService

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/users", tags=["users"])


@auth_router.get("/config", response_model=ApiResult[AuthConfigPublic], summary="登录页配置")
def auth_config() -> ApiResult[AuthConfigPublic]:
    return ApiResult.ok(AuthConfigPublic(dev_login_enabled=dev_auth_enabled()))


@auth_router.post("/dev-login", response_model=ApiResult[TokenPublic], summary="开发者一键登录")
def dev_login(
    users: UserService = Depends(get_users),
) -> ApiResult[TokenPublic]:
    if not dev_auth_enabled():
        raise AuthError("开发者模式未开启")
    user, token = perform_dev_login(users)
    return ApiResult.ok(_token_public(user, token))


@auth_router.post("/register", response_model=ApiResult[TokenPublic], summary="注册并登录")
def register(
    body: RegisterBody,
    users: UserService = Depends(get_users),
) -> ApiResult[TokenPublic]:
    user, token = users.create_and_login(
        email=body.email, password=body.password, nickname=body.nickname
    )
    return ApiResult.ok(_token_public(user, token))


@auth_router.post("/login", response_model=ApiResult[TokenPublic], summary="登录")
def login(
    body: LoginBody,
    users: UserService = Depends(get_users),
) -> ApiResult[TokenPublic]:
    user, token = users.login(email=body.email, password=body.password)
    return ApiResult.ok(_token_public(user, token))


@auth_router.post("/logout", response_model=ApiResult[LogoutPublic], summary="退出登录")
def logout(
    token: str = Depends(get_current_token),
    users: UserService = Depends(get_users),
) -> ApiResult[LogoutPublic]:
    users.logout(token)
    return ApiResult.ok(LogoutPublic())


@auth_router.get("/me", response_model=ApiResult[UserPublic], summary="当前用户")
def auth_me(user: UserRecord = Depends(get_current_user)) -> ApiResult[UserPublic]:
    return ApiResult.ok(_user_public(user))


@users_router.post("", response_model=ApiResult[UserPublic], summary="创建用户")
def create_user(
    body: RegisterBody,
    users: UserService = Depends(get_users),
) -> ApiResult[UserPublic]:
    """只建账号，不签发令牌。"""
    user = users.create_user(
        email=body.email, password=body.password, nickname=body.nickname
    )
    return ApiResult.ok(_user_public(user))


@users_router.get("/me", response_model=ApiResult[UserPublic], summary="当前用户")
def users_me(user: UserRecord = Depends(get_current_user)) -> ApiResult[UserPublic]:
    return ApiResult.ok(_user_public(user))


@users_router.delete("/me", response_model=ApiResult[DeactivatePublic], summary="注销用户")
def deactivate_me(
    user: UserRecord = Depends(get_current_user),
    users: UserService = Depends(get_users),
) -> ApiResult[DeactivatePublic]:
    users.deactivate(user.id)
    return ApiResult.ok(DeactivatePublic())


def _user_public(user: UserRecord) -> UserPublic:
    return UserPublic(
        id=user.id,
        email=user.email,
        nickname=user.nickname,
        is_active=user.is_active,
    )


def _token_public(user: UserRecord, token: str) -> TokenPublic:
    return TokenPublic(access_token=token, token_type="bearer", user=_user_public(user))
