"""项目日志。只打控制台，不做 JSON / 轮转 / 远程上报。"""

from __future__ import annotations

import logging
import os
import sys

_configured = False

_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"


def setup_logging(level: str | None = None) -> None:
    """只初始化一次。级别读 LOG_LEVEL，默认 INFO。"""
    global _configured
    if _configured:
        return

    name = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    log_level = getattr(logging, name, logging.INFO)

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATEFMT))

    root = logging.getLogger("talentlens")
    root.setLevel(log_level)
    if not root.handlers:
        root.addHandler(handler)
    root.propagate = False

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """返回 talentlens.* 下的子 logger，并确保已 setup。"""
    setup_logging()
    if name == "talentlens" or name.startswith("talentlens."):
        return logging.getLogger(name)
    return logging.getLogger(f"talentlens.{name}")
