"""HTTP 控制器。"""

from src.api.controllers.interviews import router as interviews_router
from src.api.controllers.parse import router as parse_router

__all__ = ["interviews_router", "parse_router"]
