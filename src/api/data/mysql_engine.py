"""兼容旧 import；显式要求 MySQL 时用。"""

from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Engine

from src.api.data.http_engine import _mysql_engine
from src.api.data.mysql_config import mysql_config_from_env
from src.interview.exceptions import InterviewError


class MysqlConfigError(InterviewError):
    """显式要求 MySQL 但未配 MYSQL_PASSWORD。"""


def mysql_engine_from_settings(settings: Any) -> Engine:
    """仅 MySQL；无密码抛错。常规启动请用 http_engine_from_settings。"""
    config = mysql_config_from_env()
    if config is None:
        raise MysqlConfigError("HTTP 走 MySQL 时请在 .env 设置 MYSQL_PASSWORD")
    return _mysql_engine(config)
