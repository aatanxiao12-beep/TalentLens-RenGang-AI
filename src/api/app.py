"""TalentLens HTTP 适配层。领域逻辑仍在 src.interview / src.summary。"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.controllers.asr import router as asr_router
from src.api.controllers.interviews import router as interviews_router
from src.api.controllers.parse import router as parse_router
from src.api.data.http_engine import http_engine_from_settings, http_store_kind, sqlite_path_from_env
from src.api.data.mysql_parse_draft_repo import MysqlParseDraftRepository
from src.api.data.mysql_session_repo import MysqlSessionRepository
from src.api.data.parse_draft_repo import MemoryParseDraftRepository, ParseDraftRepository
from src.api.data.session_repo import SessionRepository
from src.api.deps import ApiContext
from src.api.errors import register_exception_handlers
from src.api.result import ApiResult
from src.api.security import resolve_jwt_secret
from src.api.services.interview_service import InterviewService
from src.api.services.parse_service import ParseService
from src.api.settings import ApiSettings, load_api_settings
from src.api.users.controller import auth_router, users_router
from src.api.users.service import UserService
from src.api.users.store import create_memory_user_engine
from src.interview.agent import InterviewAgent
from src.llm.gateway import create_gateway
from src.utils.logger import get_logger

logger = get_logger("api")


def create_app(
    *,
    agent: InterviewAgent | None = None,
    repo: SessionRepository | None = None,
    parse_drafts: ParseDraftRepository | None = None,
    user_service: UserService | None = None,
    settings: ApiSettings | None = None,
) -> FastAPI:
    """组装 FastAPI。测试传入假 Agent、文件会话仓储、内存解析稿；用户走 SQLite。"""
    cfg = settings if settings is not None else load_api_settings()
    test_mode = repo is not None
    jwt_secret = resolve_jwt_secret(cfg, test_mode=test_mode)
    if repo is not None:
        session_repo = repo
        drafts = parse_drafts if parse_drafts is not None else MemoryParseDraftRepository()
        users = user_service or UserService(
            create_memory_user_engine(),
            jwt_secret=jwt_secret,
            expire_hours=cfg.jwt_expire_hours,
        )
    else:
        engine = http_engine_from_settings(cfg)
        if http_store_kind(engine) == "sqlite":
            logger.info("HTTP 使用本地 SQLite: %s", sqlite_path_from_env())
        session_repo = MysqlSessionRepository(engine)
        drafts = parse_drafts if parse_drafts is not None else MysqlParseDraftRepository(engine)
        users = user_service or UserService(
            engine,
            jwt_secret=jwt_secret,
            expire_hours=cfg.jwt_expire_hours,
        )
    llm_agent = agent if agent is not None else InterviewAgent(
        # 解析/对照 JSON 较长，2048 会截断 MatchReport
        create_gateway(temperature=0, max_tokens=8192)
    )
    service = InterviewService(llm_agent, session_repo)
    parse_service = ParseService(llm_agent.gateway, drafts)
    ctx = ApiContext(
        agent=llm_agent,
        repo=session_repo,
        service=service,
        parse_service=parse_service,
        users=users,
        settings=cfg,
    )

    app = FastAPI(title="TalentLens", version="0.1.0")
    app.state.ctx = ctx
    register_exception_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(parse_router)
    app.include_router(asr_router)
    app.include_router(interviews_router)

    @app.get("/health", response_model=ApiResult[dict], summary="探活")
    def health() -> ApiResult[dict]:
        """进程可用即返回 ok。"""
        return ApiResult.ok({"status": "ok"})

    return app
