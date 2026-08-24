"""HTTP 持久化引擎：配 MYSQL_PASSWORD 走 MySQL，否则降级本地 SQLite。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine

from src.api.data.mysql_config import MySQLConfig, mysql_config_from_env
from src.utils.envfile import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_SQLITE_PATH = _REPO_ROOT / "data" / "http" / "talentlens.sqlite3"


def http_store_kind(engine: Engine) -> str:
    """当前引擎方言：mysql 或 sqlite。"""
    return engine.dialect.name


def sqlite_path_from_env() -> Path:
    """SQLite 文件路径；测试可通过 HTTP_SQLITE_PATH 指向临时目录。"""
    load_dotenv()
    raw = (os.getenv("HTTP_SQLITE_PATH") or "").strip()
    if raw:
        return Path(raw)
    return _DEFAULT_SQLITE_PATH


def http_engine_from_settings(settings: Any) -> Engine:
    """有 MySQL 配置则连 MySQL，否则用本地 SQLite 文件（开箱即用）。"""
    config = mysql_config_from_env()
    if config is not None:
        return _mysql_engine(config)
    return _sqlite_engine()


def _mysql_engine(config: MySQLConfig) -> Engine:
    user = quote_plus(config.user)
    pwd = quote_plus(config.password)
    url = (
        f"mysql+pymysql://{user}:{pwd}@{config.host}:{config.port}/"
        f"{config.database}?charset=utf8mb4"
    )
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600)


def _sqlite_engine() -> Engine:
    path = sqlite_path_from_env()
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{path.as_posix()}"
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine
