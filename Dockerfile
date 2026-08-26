# =============================================================================
# TalentLens 后端 API 镜像
# 用途：HTTP（FastAPI）+ 面试 / 解析 / 用户模块
# 构建：docker build -t talentlens-api .
# 运行：docker run --rm -p 8000:8000 --env-file .env \
#         -v "%cd%/data/http:/app/data/http" talentlens-api
# 说明：密钥用 --env-file / compose 注入，不要 COPY .env 进镜像
# =============================================================================

# 官方精简 Python；3.12 与本地开发常见版本对齐
FROM python:3.12-slim

# 构建期不写 .pyc；日志立刻刷出，方便 docker logs 查看
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 部分依赖（如 pymupdf / chromadb 传递包）在 slim 上可能需要编译工具；
# 装完后删 apt 缓存，减小层体积
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
    && rm -rf /var/lib/apt/lists/*

# 先只拷依赖清单：requirements 不变时复用 pip 缓存层，改代码不必重装 chromadb
COPY requirements.txt .

RUN pip install -r requirements.txt

# 业务代码与配置（不要把 .venv、.env、data 运行时库拷进来，见 .dockerignore）
COPY config/ config/
COPY src/ src/
COPY samples/ samples/

# SQLite 降级目录：未配 MYSQL_PASSWORD 时写入此处；运行时请用 -v 挂卷持久化
RUN mkdir -p data/http data/sessions data/rag/chroma

# 文档声明端口；真正映射由 -p 或 compose ports 完成
EXPOSE 8000

# 健康检查：依赖 curl；失败则编排器可判定不健康
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

# 必须监听 0.0.0.0：config/api.toml 默认 127.0.0.1，容器内会导致宿主机 -p 映射失败
# factory=True 对应 create_app；单进程即可（面试会话锁为进程内 asyncio.Lock）
CMD ["uvicorn", "src.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
