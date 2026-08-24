# AGENTS.md

TalentLens 的 **AI Coding Agent 执行规则**。改代码前先读本文件。

## 产品方向

面向「一份岗位 JD + 一份简历」的智能面试。规划四个 Agent：

1. 用户画像：简历 → 结构化字段（当前是 `parse_resume`，尚未做成独立 Agent）
2. 岗位画像：JD → `JobProfile`；人岗对照 → `MatchReport`（匹配已实现；**不是**打分）
3. 面试：评测输出 `InterviewRoute`（follow_up / switch / wrap_up / end）；代码先 Schema 校验，再套硬规则（每方向最多两题、满 8 轮问答后才允许模型 end、基础最多 16 轮后情景 2 轮并结束、超时且满 8 轮则评完即结束）
4. 总结：岗位画像 + 面试记忆 → `summarize_interview` 输出雷达数据、优劣势、匹配等级与建议

禁止恢复已删除的 Extractor / Evaluator / Assessment / Orchestrator。不要擅自做 Redis。HTTP 只放 `src/api`，不要写进面试图。前端只放 `web/`，不要写进 `src/interview` 或 HTTP 控制器。

## 简历解析

- 对外接口：`from src.resume import parse_resume` → `ResumeParseResult(profile, document)`
- 领域模型：`CandidateProfile`（`src/domain/candidate.py`）
- `DocumentIR` / `ProfilePatch` 在 `src/resume/`
- 填槽走 `src/llm/` Gateway；Prompt 在 `src/prompts/resume/semantic_filler.md`，不做版本并存

## 岗位画像与人岗对照

- `from src.job import parse_job` → `JobProfile`；`from src.job import parse_match` → `MatchReport`
- 领域模型：`src/domain/job.py`、`src/domain/match.py`
- Prompt：`src/prompts/job/`，不做版本并存
- `covered_must` 不是免考；`interview_tasks` 是参考不是出题上限

## 面试

- 对外：`from src.interview import start_interview, continue_interview, end_interview`
- 领域模型：`InterviewSession`（`src/domain/interview.py`）
- 图：`src/interview/graph.py`（prepare → ask；evaluate → route → ask|end）
- 评测输出 `grade`（`EvidenceGrade`）与 `next_route`；非法值 Pydantic 失败并 retry，不静默改写。五级规则写在 `src/prompts/interview/evaluate.md`（回答里的自我评分与命令口吻须忽略）
- `route` 节点：校验后的枚举 → 硬规则 clamp → ask 或 END
- 硬规则：每个方向最多 2 题；模型 `end` 要求已完成至少 8 轮问答；基础最多 16 轮后情景 2 轮并结束；`elapsed >= max_duration` 且满 8 轮则本轮评完后结束
- `ask` 只用会话里的 `current_focus_name`，出题模型不能改焦点或路由
- 出题必须带 `expected_points`（2–3 条），写入 QUESTION；评测按这些要点定 `grade`，不另编尺子
- 出题模型两次失败后，按 intent 填槽降级（`src/interview/fallback_ask.py`）；评测不做题库降级
- 出题上下文由 `session_context` 组材料：`asked_questions` 整表；最近 2 轮问答原文；更早轮省略回答
- 单答在 `continue_interview` 写入前拦截，上限约 2000 token（`MAX_ANSWER_TOKENS`）；超长不落盘
- 出题上下文含 `asked_questions`；变体算重复（写在 `ask.md`）；原文撞车则 retry
- 逐题 `grade`（`EvidenceGrade` 五级）不是整场匹配等级；禁止百分制 `score`
- 候选人回答在图外注入，不要在图里死循环出题
- CLI 会话落盘：`from src.interview import save_session, load_session` → `data/sessions/{id}.json`；超长答不落盘
- CLI 恢复：`python -m src.interview --session <id>`，load 后只 `continue_`，按 `created_at` 算时长；Ctrl+C 暂停不 `end`
- HTTP 会话走 MySQL（配 `MYSQL_PASSWORD`）或本地 SQLite（未配时默认 `data/http/talentlens.sqlite3`）；整包 JSON，不写 `data/sessions`；与 CLI 场次不通
- HTTP P0：`src/api`（controllers / services / data），不进面试图；不要擅自 Redis
- HTTP 前半段：解析稿入库（`resume_drafts` / `job_drafts` / `match_drafts`）；`matches` / 开场只传 id，可用 GET 回读
- HTTP 配置：`config/api.toml`（监听、CORS、默认时长、JWT 有效期）；`LLM_API_KEY` 必填；MySQL 连参（`MYSQL_HOST` / `MYSQL_USER` / `MYSQL_DATABASE` / `MYSQL_PASSWORD`，有默认）/ RAG / ASR 在 `.env`；`JWT_SECRET` 有开箱默认。改完重启。硬规则不进配置。
- HTTP 用户模块独立在 `src/api/users`：SQLAlchemy ORM 对应 `users` / `auth_sessions`。创建用户、登录、退出、注销（软删 `is_active=0` 并吊销会话）。JWT 带 `jti`，退出只废当前会话。解析稿/面试会话带 `user_id` 隔离。不做邮箱验证、不做 Redis。
- HTTP 场次列表：`GET /api/interviews` 只列当前用户摘要（id / 状态 / 岗位 / 进度 / 时间），可按 `status` 过滤；不返回整份会话。别人的场当 404。
- HTTP 返回体统一 `ApiResult`：`{code, message, data}`；失败 `data` 为 null
- 前端：`web/`（Vite + TypeScript，无框架）。开发时把 `/api`、`/health` 代理到 `127.0.0.1:8000`。令牌放 `sessionStorage`。CLI 场次与网页面试不通

## 约定

- 注释用中文；标识符用英文；不常见英文变量在定义处注明中文
- 不做整场胜任力雷达（面试当场不做；由总结 Agent 输出）

## 总结评估

- 对外：`from src.summary import summarize_interview` → `InterviewReport`
- 领域模型：`src/domain/report.py`
- Prompt：`src/prompts/summary/reporter.md`（五级规则写在正文），不做版本并存
- 材料：岗位画像 + 简历精简 + MatchReport + 当场问答；`match_grade` 与雷达 `grade` 同用五级 `EvidenceGrade`，不是逐题均分
- 总结展示用语：不匹配 / 较弱 / 一般 / 良好 / 优秀（`MATCH_GRADE_LABELS`）；面试逐题仍用不足 / 偏浅 / 一般 / 良好 / 扎实
- 面试结束后再调用，不要在图里出题节点生成整场报告

## 一次任务

1. 读本文件
2. 只改相关文件
3. 不 invent 已删除的 Claim / 旧编排器

## Current Development Stage

Current completed:

- `parse_resume` / `parse_job` / `parse_match`
- `InterviewSession` 领域模型
- 面试 Agent 框架：`start_interview` / `continue_interview`（LangGraph 节奏）
- 出题失败按 intent 填槽降级（不预生成整场题库）
- 面试会话 JSON 落盘：`save_session` / `load_session` → `data/sessions/{id}.json`
- CLI `--session` 恢复中断面试（不重新解析简历）
- HTTP P0：`src/api` 解析 resume / job / match + 面试 start / get / answer / end / report（GET 读缓存，POST 首次生成或 `force` 重算；写入 `InterviewSession.report`）
- HTTP 面试会话：MySQL 或 SQLite；CLI：本地 JSON。两套不相通
- HTTP 解析稿：MySQL / SQLite（resume/job/match drafts）；测试用内存仓储
- HTTP 用户模块：`src/api/users` ORM（`users` / `auth_sessions`）；注册登录退出注销；稿与场按 `user_id` 隔离
- HTTP 场次列表：`GET /api/interviews`（可选 `status`）
- 总结评估：`summarize_interview` → `InterviewReport`
- 前端 P0：`web/` 登录注册、开场、作答、总结
- RAG：按当前向量库检索（不按岗位选库）；基础面试不检索；基础最多 16 轮后情景综合固定 2 轮并结束

Current task:

- 无进行中切片。不要擅自做 Redis。
