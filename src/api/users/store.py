"""用户模块引擎与建表。测试用 SQLite 内存库，生产共用 HTTP 的 MySQL。"""

from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from src.api.users.exceptions import UserStoreError
from src.api.users.models import UserBase


def create_memory_user_engine() -> Engine:
    """进程内 SQLite。StaticPool 让 FastAPI 测试多请求共用同一库。"""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    ensure_user_schema(engine)
    return engine


def ensure_user_schema(engine: Engine) -> None:
    """ORM 建表；旧 MySQL users 表补 is_active / deactivated_at。"""
    try:
        UserBase.metadata.create_all(engine)
        _migrate_users_columns(engine)
    except Exception as exc:
        raise UserStoreError(f"无法初始化用户表: {exc}") from exc


def _migrate_users_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        return
    columns = {item["name"] for item in inspector.get_columns("users")}
    mysql = engine.dialect.name == "mysql"
    with engine.begin() as conn:
        if "is_active" not in columns:
            if mysql:
                conn.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN is_active TINYINT(1) NOT NULL DEFAULT 1"
                    )
                )
            else:
                conn.execute(
                    text("ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1")
                )
        if "deactivated_at" not in columns:
            conn.execute(text("ALTER TABLE users ADD COLUMN deactivated_at DATETIME"))
