"""创建用户 / 登录 / 退出 / 注销。会话行决定令牌是否仍有效。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.users.exceptions import (
    AuthError,
    UserConflictError,
    UserNotFoundError,
    UserStoreError,
)
from src.api.users.models import AuthSession, User
from src.api.users.records import UserRecord
from src.api.users.security import (
    decode_access_token,
    encode_access_token,
    hash_password,
    verify_password,
)
from src.api.users.store import ensure_user_schema
from src.utils.logger import get_logger

logger = get_logger("api.users")


def _utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class UserService:
    def __init__(
        self,
        engine: Engine,
        *,
        jwt_secret: str,
        expire_hours: int,
    ) -> None:
        ensure_user_schema(engine)
        self._engine = engine
        self._jwt_secret = jwt_secret
        self._expire_hours = expire_hours

    def create_user(self, *, email: str, password: str, nickname: str) -> UserRecord:
        now = _utc_naive()
        user = User(
            email=email,
            password_hash=hash_password(password),
            nickname=nickname or email.split("@", 1)[0],
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        try:
            with Session(self._engine) as session:
                session.add(user)
                session.commit()
                session.refresh(user)
                record = _to_record(user)
        except IntegrityError as exc:
            raise UserConflictError(f"邮箱已注册: {email}") from exc
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法写入用户: {exc}") from exc
        logger.info("user created id=%s", record.id)
        return record

    def create_and_login(
        self, *, email: str, password: str, nickname: str
    ) -> tuple[UserRecord, str]:
        record = self.create_user(email=email, password=password, nickname=nickname)
        return self._issue_token(record)

    def login(self, *, email: str, password: str) -> tuple[UserRecord, str]:
        try:
            with Session(self._engine) as session:
                user = session.scalar(select(User).where(User.email == email))
                if user is None or not verify_password(password, user.password_hash):
                    raise AuthError("邮箱或密码不正确")
                if not user.is_active:
                    raise AuthError("账号已注销")
                record = _to_record(user)
        except AuthError:
            raise
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法读取用户: {exc}") from exc
        return self._issue_token(record)

    def logout(self, token: str) -> None:
        _user_id, _email, jti = decode_access_token(token, secret=self._jwt_secret)
        now = _utc_naive()
        try:
            with Session(self._engine) as session:
                row = session.scalar(select(AuthSession).where(AuthSession.jti == jti))
                if row is None:
                    raise AuthError("登录已失效，请重新登录")
                if row.revoked_at is None:
                    row.revoked_at = now
                    session.commit()
        except AuthError:
            raise
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法退出登录: {exc}") from exc

    def deactivate(self, user_id: int) -> UserRecord:
        """注销：停用账号并吊销全部登录。"""
        now = _utc_naive()
        try:
            with Session(self._engine) as session:
                user = session.get(User, user_id)
                if user is None:
                    raise UserNotFoundError(f"找不到用户: {user_id}")
                user.is_active = False
                user.deactivated_at = now
                user.updated_at = now
                session.execute(
                    update(AuthSession)
                    .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
                    .values(revoked_at=now)
                )
                session.commit()
                session.refresh(user)
                record = _to_record(user)
        except UserNotFoundError:
            raise
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法注销用户: {exc}") from exc
        logger.info("user deactivated id=%s", user_id)
        return record

    def user_from_token(self, token: str) -> UserRecord:
        user_id, _email, jti = decode_access_token(token, secret=self._jwt_secret)
        now = _utc_naive()
        try:
            with Session(self._engine) as session:
                row = session.scalar(select(AuthSession).where(AuthSession.jti == jti))
                if row is None or row.revoked_at is not None or row.expires_at <= now:
                    raise AuthError("登录已失效，请重新登录")
                user = session.get(User, user_id)
                if user is None or user.id != row.user_id:
                    raise AuthError("登录已失效，请重新登录")
                if not user.is_active:
                    raise AuthError("账号已注销")
                return _to_record(user)
        except AuthError:
            raise
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法读取用户: {exc}") from exc

    def get_by_id(self, user_id: int) -> UserRecord:
        try:
            with Session(self._engine) as session:
                user = session.get(User, user_id)
                if user is None:
                    raise UserNotFoundError(f"找不到用户: {user_id}")
                return _to_record(user)
        except UserNotFoundError:
            raise
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法读取用户: {exc}") from exc

    def _issue_token(self, record: UserRecord) -> tuple[UserRecord, str]:
        jti = uuid4().hex
        now = _utc_naive()
        expires_at = now + timedelta(hours=self._expire_hours)
        try:
            with Session(self._engine) as session:
                session.add(
                    AuthSession(
                        user_id=record.id,
                        jti=jti,
                        expires_at=expires_at,
                        created_at=now,
                    )
                )
                session.commit()
        except SQLAlchemyError as exc:
            raise UserStoreError(f"无法写入登录会话: {exc}") from exc
        token = encode_access_token(
            user_id=record.id,
            email=record.email,
            jti=jti,
            secret=self._jwt_secret,
            expire_hours=self._expire_hours,
        )
        return record, token


def _to_record(user: User) -> UserRecord:
    return UserRecord(
        id=int(user.id),
        email=user.email,
        nickname=user.nickname,
        is_active=bool(user.is_active),
        created_at=_aware(user.created_at),
    )
