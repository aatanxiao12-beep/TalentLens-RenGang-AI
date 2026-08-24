"""MySQL 连接参数，全部从 .env 读取。"""

from __future__ import annotations

import os
from dataclasses import dataclass

from src.utils.envfile import load_dotenv

_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 3306
_DEFAULT_DATABASE = "talentlens"
_DEFAULT_USER = "root"


@dataclass(frozen=True)
class MySQLConfig:
    host: str
    port: int
    database: str
    user: str
    password: str


def mysql_config_from_env() -> MySQLConfig | None:
    """有 MYSQL_PASSWORD 则返回连接配置；否则 None（走 SQLite 降级）。"""
    load_dotenv()
    password = (os.getenv("MYSQL_PASSWORD") or "").strip()
    if not password:
        return None
    return MySQLConfig(
        host=_env_str("MYSQL_HOST", _DEFAULT_HOST),
        port=_env_int("MYSQL_PORT", _DEFAULT_PORT),
        database=_env_str("MYSQL_DATABASE", _DEFAULT_DATABASE),
        user=_env_str("MYSQL_USER", _DEFAULT_USER),
        password=password,
    )


def _env_str(key: str, default: str) -> str:
    raw = os.getenv(key)
    if raw is None or not str(raw).strip():
        return default
    return str(raw).strip()


def _env_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or not str(raw).strip():
        return default
    return int(str(raw).strip())
