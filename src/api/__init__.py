"""HTTP 适配层。对外：create_app。"""

from src.api.app import create_app

__all__ = ["create_app"]
