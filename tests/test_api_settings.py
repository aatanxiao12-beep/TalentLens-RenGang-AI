"""HTTP 配置：启动时读 toml。"""

from __future__ import annotations

from pathlib import Path

from src.api.settings import load_api_settings


def test_load_toml(tmp_path: Path) -> None:
    path = tmp_path / "api.toml"
    path.write_text(
        """
host = "0.0.0.0"
port = 9000
cors_origins = ["https://app.example.com"]
max_duration_minutes = 25
wrap_up_threshold_minutes = 20
jwt_expire_hours = 24
""",
        encoding="utf-8",
    )
    settings = load_api_settings(path)
    assert settings.host == "0.0.0.0"
    assert settings.port == 9000
    assert settings.cors_origins == ("https://app.example.com",)
    assert settings.max_duration_minutes == 25
    assert settings.jwt_expire_hours == 24


def test_missing_file_uses_defaults(tmp_path: Path) -> None:
    settings = load_api_settings(tmp_path / "missing.toml")
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.max_duration_minutes == 40
    assert settings.jwt_expire_hours == 72
