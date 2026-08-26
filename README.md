# 🎯 TalentLens

[Python](https://www.python.org/)
[FastAPI](https://fastapi.tiangolo.com/)
[LangGraph](https://github.com/langchain-ai/langgraph)
[License](LICENSE)

**LLM 驱动的智能面试与人岗评估系统**

一份简历 + 一份 JD → 结构化画像 · 多轮追问 · 情景综合 · 胜任力总结

*LLM-powered interview & job-fit assessment: resume/JD profiling, adaptive Q&A, scenario synthesis, competency report.*

**[产品预览](#-产品预览)** · **[功能特性](#-功能特性)** · **[快速开始](#-快速开始)** · **[Docker 部署](#-docker-部署api--mysql)** · **[配置说明](#️-配置说明)** · **[API 概览](#-api-概览)** · **[项目结构](#-项目结构)**

---

## 🖥️ 产品预览

| 登录 / 开发者模式 | 开场准备（简历 · 岗位 · 对照） |
| :---: | :---: |
| ![登录页](docs/screenshots/login.png) | ![开场准备](docs/screenshots/prepare.png) |

| 智能面试（基础 + 情景综合） | 总结报告（雷达 · 匹配等级 · 建议） |
| :---: | :---: |
| ![面试作答](docs/screenshots/interview.png) | ![总结报告](docs/screenshots/report.png) |


---



## ✨ 功能特性


| 模块            | 能力                                                |
| ------------- | ------------------------------------------------- |
| **简历解析**      | PDF / DOCX → `CandidateProfile` 结构化画像（经历、技能、项目等）  |
| **岗位解析**      | 岗位名称 + JD → `JobProfile`（必会项、加分项、面试关注点）           |
| **人岗对照**      | 简历 × 岗位 → `MatchReport`（覆盖项、缺口、面试任务参考）            |
| **智能面试**      | LangGraph 编排：出题 → 作答 → 五级评测 → 追问 / 换焦点 / 收尾       |
| **硬规则保障**     | 每方向最多 2 题；至少 8 轮后才可结束；基础最多 16 轮后进情景综合 2 轮         |
| **情景综合（RAG）** | 可选：基于企业手册向量库出 1 条 SCN 情景线，固定 2 轮综合追问              |
| **总结评估**      | 面试结束后生成雷达图、优劣势、匹配等级（五级）与录用建议                      |
| **Web 工作台**   | 注册登录、上传简历、解析 JD、全流程面试、报告查看；Vite + TypeScript      |
| **CLI 面试**    | 终端交互式面试，会话落盘 `data/sessions/`，支持 `--session` 断点恢复 |
| **语音转写（可选）**  | OpenAI 兼容 ASR / 讯飞 IST·IAT，网页端语音作答                |




### 面试节奏（硬规则摘要）


| 规则    | 说明                                              |
| ----- | ----------------------------------------------- |
| 逐题评级  | 不足 / 偏浅 / 一般 / 良好 / 扎实（`EvidenceGrade` 五级，非百分制） |
| 每方向题数 | 同一关注点最多 **2** 题                                 |
| 最少轮次  | 未满 **8** 轮问答时，模型不可主动 `end`                      |
| 基础上限  | 基础阶段最多 **16** 轮，之后进入情景综合或结束                     |
| 情景综合  | 固定 **2** 轮，随后结束（需开启 RAG 才有检索情景）                 |
| 单答长度  | 约 **2000 token** 上限，超长拒绝落盘                      |




### 技术栈


| 类型       | 选型                                                                          |
| -------- | --------------------------------------------------------------------------- |
| **后端**   | Python 3.10+ · FastAPI · SQLAlchemy · LangGraph                             |
| **大模型**  | OpenAI Chat Completions **兼容接口**（推荐 DeepSeek；可换通义 / 智谱 / Moonshot / vLLM 等） |
| **持久化**  | 默认 **SQLite** 开箱即用；可选 **MySQL**；CLI 用本地 JSON                                |
| **向量库**  | Chroma + 阿里百炼 Embedding（RAG 可选）                                             |
| **前端**   | Vite · TypeScript（无 React 框架）                                               |
| **文档解析** | PyMuPDF · python-docx                                                       |


---



## 🔄 主链路

```mermaid
flowchart LR
  A[简历 PDF/DOCX] --> B[parse_resume]
  C[岗位 JD] --> D[parse_job]
  B --> E[CandidateProfile]
  D --> F[JobProfile]
  E --> G[parse_match]
  F --> G
  G --> H[MatchReport]
  H --> I[start_interview]
  I --> J[多轮问答]
  J --> K{情景阶段?}
  K -->|RAG 开启| L[情景综合 2 轮]
  K -->|否| M[end_interview]
  L --> M
  M --> N[summarize_interview]
  N --> O[InterviewReport]
```



```text
简历 PDF/DOCX  → parse_resume()       → CandidateProfile
岗位名称 + JD   → parse_job()          → JobProfile
画像对照        → parse_match()        → MatchReport
开场            → start_interview()    → InterviewSession + 第一题
作答            → continue_interview() → 五级程度 + 追问 / 换焦点
结束            → summarize_interview()→ 雷达 / 优劣势 / 匹配等级 / 建议
```

---



## 🚀 快速开始



### 环境要求

- Python **3.10+**（本机跑 API 时）
- Node.js **18+**（仅 Web 前端）
- 或 **Docker Desktop**（用 compose 时不必本机装 Python / MySQL）
- 任意 **OpenAI 兼容** LLM API Key（[DeepSeek](https://platform.deepseek.com) 为推荐默认）



### 方式零：Docker 部署（见下节）

不想本机装 Python / MySQL 时，用 [Docker Compose](#-docker-部署api--mysql) 一键起 API + MySQL；前端仍可本机 Vite。



### 方式一：Web 工作台（推荐本机开发）

**1. 克隆并安装**

```bash
git clone https://github.com/aatanxiao12-beep/TalentLens.git
cd TalentLens

pip install -r requirements.txt
cp .env.example .env
```

**2. 配置** `.env`**（最少只填一项）**

```env
LLM_API_KEY=你的密钥
```

其余开箱默认：`JWT_SECRET`、开发者一键登录、`RAG_ENABLED=false`、未配 MySQL 时自动 SQLite。

**3. 启动后端**

```bash
python -m src.api
# 或热重载：
uvicorn src.api.app:create_app --factory --reload --host 127.0.0.1 --port 8000
```

**4. 启动前端**

```bash
cd web
npm install
npm run dev
```

浏览器打开 **[http://127.0.0.1:5173](http://127.0.0.1:5173)**。  
`.env` 中 `DEV_AUTH_ENABLED=true` 时，登录页可使用 **开发者一键进入**。

**5. 体验流程**

1. 登录 / 注册
2. 上传简历 PDF/DOCX，粘贴或选择样本 JD
3. 生成人岗对照 → 开始面试
4. 作答至结束 → 查看总结报告

> 仓库 `samples/` 内含虚构 JD 与 RAG 教学手册（Proj-Atlas 为虚构情景，非真实客户）。

---



### 方式二：CLI 终端面试

适合本地调试 Prompt、不依赖 Web/MySQL。

```bash
pip install -r requirements.txt
# .env 中配置 LLM_API_KEY

python -m src.interview --resume "你的简历.pdf" --jd-file samples/java_backend_jd.txt
# 中断后恢复（不重新解析简历）：
python -m src.interview --session <session_id>
```

CLI 会话写入 `data/sessions/*.json`，与 **HTTP 网页场次不互通**。

---



### 方式三：Python API 编程调用

```python
from src.resume import parse_resume
from src.job import parse_job, parse_match
from src.interview import start_interview, continue_interview, end_interview
from src.summary import summarize_interview

resume = parse_resume("resume.pdf")
job = parse_job("Java 开发工程师", open("samples/java_backend_jd.txt", encoding="utf-8").read())
match = parse_match(resume.profile, job)
session = start_interview(resume.profile, job, match)
session = continue_interview(session, "我在生产环境用 K8s 做过滚动发布与回滚……")
session = end_interview(session)
report = summarize_interview(session)
print(report.match_grade, report.summary)
```

---



### 可选：开启 RAG 情景综合

```bash
# .env 中设置：
# RAG_ENABLED=true
# DASHSCOPE_API_KEY=你的百炼密钥

python -m src.rag.build_index --reset
```

索引默认读取 `samples/rag/agent_handbook_chunks.jsonl`，向量库落在 `data/rag/chroma/`。

---



## 🐳 Docker 部署（API + MySQL）

用仓库根目录的 `Dockerfile` + `docker-compose.yml` 启动后端与数据库。  
**不必**本机安装 Python / MySQL；**前端**仍建议本机 `web/`（Vite 开发服务器代理到 `:8000`）。

### 前置

- 安装 [Docker Desktop](https://www.docker.com/products/docker-desktop/)（含 `docker compose`）
- 仓库根目录准备 `.env`（密钥不进镜像，启动时注入）

### 一键启动

```bash
git clone https://github.com/aatanxiao12-beep/TalentLens.git
cd TalentLens

cp .env.example .env
# 编辑 .env，至少填写：
#   LLM_API_KEY=你的密钥
#   MYSQL_PASSWORD=任意非空密码   # 同时作为容器内 MySQL root 密码

docker compose up --build
```

首次会拉取 `mysql:8.4`、构建 `talentlens-api`，并初始化数据卷（约 1～2 分钟）。就绪后：

| 入口 | 地址 |
| ---- | ---- |
| 健康检查 | [http://localhost:8000/health](http://localhost:8000/health) |
| HTTP API | `http://localhost:8000/api/...` |
| 宿主机连 MySQL（可选，Navicat 等） | `localhost:3307`（映射到容器内 `3306`） |

另开终端起前端：

```bash
cd web
npm install
npm run dev
```

浏览器打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。

### 环境变量如何进入容器

- `env_file: .env`：把根目录 `.env` 注入 `api` 容器（等价于 `docker run --env-file`）
- compose 再覆盖：`MYSQL_HOST=mysql`（**服务名**，不是 `127.0.0.1`）
- `.env` 被 `.dockerignore` 排除，**不会**打进镜像；改 `.env` 后需重启容器生效

### 架构示意

```text
浏览器 / Vite (宿主机 :5173)
        │  代理 /api → localhost:8000
        ▼
api 容器 (:8000)  ←── ports "8000:8000"
        │  MYSQL_HOST=mysql
        ▼
mysql 容器 (:3306)  ←── 卷 mysql_data → /var/lib/mysql
        ▲
        └── 可选：宿主机 localhost:3307 → 容器 3306
```

- API 与 MySQL 在同一 compose 网络内通信，**不经过**宿主机 `3307`
- 本机若已占用 `3306`，宿主机映射已改为 `3307`，避免端口冲突
- 表结构由 API 启动时自动 `CREATE`，无需手建表

### 常用命令

```bash
docker compose up --build    # 构建（有改动时）并前台启动
docker compose up -d         # 后台启动（镜像已有时可省略 --build）
docker compose logs -f api   # 跟 API 日志
docker compose stop          # 停止容器，保留容器与数据卷
docker compose start         # 再次启动已 stop 的容器
docker compose down          # 停止并删除容器/网络；保留 mysql_data 卷
docker compose down -v       # 同上并删除卷（库数据清空）
```

**是否要重新 `--build`？**

| 改动内容 | 是否需要 `--build` |
| -------- | ------------------ |
| 仅改 `.env` | 否，`down` 后再 `up`（或 `restart`）即可 |
| 改 `src/`、`requirements.txt`、`Dockerfile` | 是，`docker compose up --build` |
| 未改代码，只重启 | 否，`docker compose up` / `start` |

### 单独构建 / 运行 API 镜像（可选）

```bash
docker build -t talentlens-api .
docker run --rm -p 8000:8000 --env-file .env talentlens-api
```

无 compose 时需自备可达的 MySQL，并在 `.env` 中配置 `MYSQL_HOST` 等；未配 `MYSQL_PASSWORD` 时 API 会降级为容器内 SQLite（需自行挂卷持久化 `data/http`）。

---



## ⚙️ 配置说明



### 必填 vs 可选


| 变量                      | 必填  | 说明                                        |
| ----------------------- | --- | ----------------------------------------- |
| `LLM_API_KEY`           | ✅   | 大模型密钥                                     |
| `LLM_MODEL_ID`          | 有默认 | 模型名，默认 `deepseek-v4-flash`                |
| `LLM_BASE_URL`          | 有默认 | 兼容接口地址，默认 DeepSeek                        |
| `JWT_SECRET`            | 有默认 | 生产环境请换随机长串                                |
| `DEV_AUTH_ENABLED`      | 有默认 | 本地 `true` 一键登录；**生产务必关闭**                 |
| `MYSQL_PASSWORD`        | 否   | 不配则 SQLite `data/http/talentlens.sqlite3` |
| `RAG_*` / `DASHSCOPE_*` | 否   | 情景检索；默认 `RAG_ENABLED=false`               |
| `ASR_*` / `IFLYTEK_*`   | 否   | 网页语音转写                                    |


完整模板见 `[.env.example](.env.example)`。  
HTTP 监听、CORS、默认面试时长见 `[config/api.toml](config/api.toml)`。

### 大模型（OpenAI 兼容）


| 厂商           | `LLM_BASE_URL` 示例                                   |
| ------------ | --------------------------------------------------- |
| DeepSeek（推荐） | `https://api.deepseek.com`                          |
| 通义兼容模式       | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| Moonshot     | `https://api.moonshot.cn/v1`                        |
| 本地 vLLM      | `http://127.0.0.1:8000/v1`                          |


也支持别名：`OPENAI_MODEL` / `OPENAI_API_KEY` / `OPENAI_BASE_URL`。

### MySQL（可选）

```sql
CREATE DATABASE talentlens CHARACTER SET utf8mb4;
```

```env
MYSQL_HOST=127.0.0.1
MYSQL_USER=root
MYSQL_DATABASE=talentlens
MYSQL_PASSWORD=你的密码
```

**无需手动建表**，启动时自动 `CREATE IF NOT EXISTS`。

---



## 📋 API 概览

统一响应：`{ "code": 200, "message": "ok", "data": { ... } }`  
除 `/health`、注册、登录外，请求头需 `Authorization: Bearer <token>`。


| 方法   | 路径                             | 说明                            |
| ---- | ------------------------------ | ----------------------------- |
| GET  | `/health`                      | 探活                            |
| POST | `/api/auth/register`           | 注册并登录                         |
| POST | `/api/auth/login`              | 登录                            |
| POST | `/api/auth/dev-login`          | 开发者一键登录（需 `DEV_AUTH_ENABLED`） |
| POST | `/api/resumes`                 | 上传解析简历 → `resume_id`          |
| POST | `/api/jobs`                    | 解析岗位 → `job_id`               |
| POST | `/api/matches`                 | 人岗对照 → `match_id`             |
| POST | `/api/interviews`              | 开场面试                          |
| GET  | `/api/interviews`              | 我的场次列表                        |
| GET  | `/api/interviews/{id}`         | 当前题目与进度                       |
| POST | `/api/interviews/{id}/answers` | 提交作答                          |
| POST | `/api/interviews/{id}/end`     | 人工结束                          |
| POST | `/api/interviews/{id}/report`  | 生成总结（须已结束）                    |


---



## 📊 总结报告示例

```text
═══════════════════════════════════════
  TalentLens 面试评估报告
═══════════════════════════════════════

岗位匹配：良好
综合摘要：候选人在 Kubernetes 与发布流程上有可核验实践……

雷达维度：
  · 后端工程     ████████░░  良好
  · 云原生运维   ██████░░░░  一般
  · 问题排查     ███████░░░  良好

优势：
  · 能描述滚动发布与回滚的具体步骤与监控信号

待验证 / 不足：
  · 服务网格（Istio）仅停留在了解层面

建议：可进入下一轮技术面，重点追云原生与服务治理……
```

> 以上为示意文本；实际字段以 `InterviewReport` 与前端渲染为准。

---



## 📁 项目结构

```text
TalentLens/
├── config/api.toml          # HTTP 监听、CORS、面试默认时长
├── docs/screenshots/        # README 产品截图
├── samples/                 # 虚构 JD、RAG 手册切片
├── src/
│   ├── api/                 # FastAPI、用户、解析稿、面试 HTTP
│   ├── domain/              # CandidateProfile / JobProfile / InterviewSession …
│   ├── interview/           # LangGraph 面试 Agent + CLI
│   ├── job/                 # 岗位解析与人岗对照
│   ├── resume/              # 简历解析
│   ├── summary/             # 总结评估 Agent
│   ├── rag/                 # Chroma 检索（情景综合）
│   ├── llm/                 # OpenAI 兼容网关
│   ├── speech/              # ASR 可选
│   └── prompts/             # 各 Agent Prompt（单版本）
├── web/                     # Vite 前端
├── tests/                   # pytest
├── Dockerfile               # API 镜像
├── docker-compose.yml       # API + MySQL
├── .dockerignore
├── requirements.txt
└── requirements-dev.txt     # 含 pytest
```

---



## 🧪 开发与测试

```bash
# 单元 / 集成测试（假 LLM Gateway，不打真实模型）
pip install -r requirements-dev.txt
python -m pytest -q

# 真实 LLM 冒烟（需 .env 且显式开启）
set TALENTLENS_LIVE=1          # Windows
export TALENTLENS_LIVE=1       # Linux / macOS
python -m pytest -m live -q
```

贡献者与 AI Agent 约定见 `[AGENTS.md](AGENTS.md)`。

---



## ❓ 常见问题

**网页面试和 CLI 能共用同一场 session 吗？**

不能。HTTP 走 SQLite/MySQL；CLI 走 `data/sessions/*.json`，两套存储隔离。

**不配 MySQL 能跑吗？**

能（本机直接跑 API 时）。省略 `MYSQL_PASSWORD` 即可，数据落在 `data/http/talentlens.sqlite3`。  
`docker compose` 场景下 **必须**设置 `MYSQL_PASSWORD`（会起独立 MySQL 容器）。

**Docker 起的库和本机 MySQL 是同一个吗？**

不是。compose 使用独立容器与卷 `mysql_data`；宿主机工具请连 `localhost:3307`，不要连本机原有的 `3306`。

**RAG 必须配吗？**

不必须。默认关闭 RAG 仍可完成基础面试；开启后会在后半段增加「情景综合」检索题。

**支持哪些 LLM？**

凡支持 OpenAI Chat Completions 且能返回 JSON 的接口均可；需支持 `response_format: json_object` 时体验最佳。

---



## 📄 License

MIT License — 详见 [LICENSE](LICENSE)（开源发布前请补充 LICENSE 文件）。

---



## ⚠️ 免责声明

本项目仅供学习、研究与内部评估流程实验，**不构成任何招聘或录用决策建议**。  
大模型输出可能存在偏差，请人工复核后再用于真实 hiring 场景。  
上传到本系统的简历与 JD 请遵守隐私与合规要求；生产部署请关闭开发者模式并更换全部密钥。

---

**如果 TalentLens 对你有帮助，欢迎 Star ⭐**

[提交 Issue](https://github.com/aatanxiao12-beep/TalentLens/issues) · [功能建议](https://github.com/aatanxiao12-beep/TalentLens/discussions)