"""HTTP 启动配置。启动时读一次 config/api.toml，改完需重启。"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PATH = _REPO_ROOT / "config" / "api.toml"
_DEFAULT_CORS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
)


@dataclass(frozen=True)
class ApiSettings:
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: tuple[str, ...] = _DEFAULT_CORS
    max_duration_minutes: int = 40
    wrap_up_threshold_minutes: int = 35
    jwt_expire_hours: int = 72
    jwt_secret: str = ""


def load_api_settings(path: Path | None = None) -> ApiSettings:
    """读 toml；文件不存在则用代码默认值。密码与 JWT_SECRET 不进文件。"""
    file = path or _DEFAULT_PATH
    data: dict = {}
    if file.is_file():
        data = tomllib.loads(file.read_text(encoding="utf-8"))

    origins = data.get("cors_origins") or list(_DEFAULT_CORS)
    return ApiSettings(
        host=str(data.get("host") or "127.0.0.1"),
        port=int(data.get("port") or 8000),
        cors_origins=tuple(str(item) for item in origins),
        max_duration_minutes=int(data.get("max_duration_minutes") or 40),
        wrap_up_threshold_minutes=int(data.get("wrap_up_threshold_minutes") or 35),
        jwt_expire_hours=int(data.get("jwt_expire_hours") or 72),
    )
