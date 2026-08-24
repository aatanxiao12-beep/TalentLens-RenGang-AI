"""从仓库根目录 .env 灌入 os.environ；非空已有值不覆盖，空值可被 .env 补上。"""

from __future__ import annotations

import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_env_text(env_path: Path) -> str:
    """Windows 上 .env 常见为 GBK；依次尝试常见编码。"""
    data = env_path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    # 最后兜底：替换非法字节，避免启动直接崩溃
    return data.decode("utf-8", errors="replace")


def load_dotenv(path: Path | None = None) -> None:
    """把 .env 读进环境变量。

    已有非空值不覆盖（便于进程环境优先）；空字符串视为未配置，允许被 .env 补上。
    """
    env_path = path or _REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    for raw in _read_env_text(env_path).splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if not key:
            continue
        existing = os.environ.get(key)
        if existing is None or not str(existing).strip():
            os.environ[key] = value
