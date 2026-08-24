"""兼容旧 import；实现已迁至 http_schema。"""

from src.api.data.http_schema import ensure_http_schema

__all__ = ["ensure_http_schema"]
