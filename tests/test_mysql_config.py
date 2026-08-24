"""MySQL 连接参数从 .env 读取。"""

from __future__ import annotations

import pytest

from src.api.data.mysql_config import mysql_config_from_env


@pytest.fixture
def block_dotenv(monkeypatch):
    noop = lambda path=None: None
    monkeypatch.setattr("src.api.data.mysql_config.load_dotenv", noop)


def test_no_password_returns_none(block_dotenv, monkeypatch) -> None:
    monkeypatch.delenv("MYSQL_PASSWORD", raising=False)
    assert mysql_config_from_env() is None


def test_password_with_defaults(block_dotenv, monkeypatch) -> None:
    monkeypatch.delenv("MYSQL_HOST", raising=False)
    monkeypatch.delenv("MYSQL_USER", raising=False)
    monkeypatch.delenv("MYSQL_DATABASE", raising=False)
    monkeypatch.delenv("MYSQL_PORT", raising=False)
    monkeypatch.setenv("MYSQL_PASSWORD", "secret")
    cfg = mysql_config_from_env()
    assert cfg is not None
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 3306
    assert cfg.user == "root"
    assert cfg.database == "talentlens"
    assert cfg.password == "secret"


def test_env_overrides_defaults(block_dotenv, monkeypatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "db.internal")
    monkeypatch.setenv("MYSQL_PORT", "3307")
    monkeypatch.setenv("MYSQL_USER", "app")
    monkeypatch.setenv("MYSQL_DATABASE", "tl_prod")
    monkeypatch.setenv("MYSQL_PASSWORD", "p@ss")
    cfg = mysql_config_from_env()
    assert cfg is not None
    assert cfg.host == "db.internal"
    assert cfg.port == 3307
    assert cfg.user == "app"
    assert cfg.database == "tl_prod"
    assert cfg.password == "p@ss"
