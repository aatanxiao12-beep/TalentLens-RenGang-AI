"""python -m src.api

监听地址与端口来自 config/api.toml。
"""

from __future__ import annotations

import uvicorn

from src.api.settings import load_api_settings


def main() -> None:
    settings = load_api_settings()
    uvicorn.run(
        "src.api.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
