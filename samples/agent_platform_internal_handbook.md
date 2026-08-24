# Agent 平台 Harness 研发手册（Demo 合成版 · 情景题知识库）

> **文档性质**  
> 本手册为 TalentLens 演示用 **虚构内部研发文档**，在科大讯飞 **公开产品文档、OpenAPI、FAQ、应用案例与开源仓库** 基础上，推演 **Harness / Runtime 研发组** 的工程约定、项目背景与 **情景化排障/设计案例**。  
> **不代表科大讯飞真实内部架构、未公开参数、真实客户数据或机密信息。**

> **适用岗位**：`samples/agent_harness_jd.txt`（Agent Runtime / Harness 研发 · 校招）  
> **出题定位**：供 RAG 检索后生成 **企业真实研发情境题**（非八股知识点背诵）

---

## 0. 公开依据与合成说明

### 0.1 参考文献（均可公开访问）


| 编号  | 来源                                          | URL                                                                                                                                                                                                                                                                                          |
| --- | ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | 讯飞星辰 Agent 开发平台 · 平台介绍                      | [https://www.xfyun.cn/doc/spark/Agent01-%E5%B9%B3%E5%8F%B0%E4%BB%8B%E7%BB%8D.html](https://www.xfyun.cn/doc/spark/Agent01-%E5%B9%B3%E5%8F%B0%E4%BB%8B%E7%BB%8D.html)                                                                                                                         |
| R2  | 星辰 Agent · 快速开始（工作流）                        | [https://www.xfyun.cn/doc/spark/Agent02-%E5%BF%AB%E9%80%9F%E5%BC%80%E5%A7%8B.html](https://www.xfyun.cn/doc/spark/Agent02-%E5%BF%AB%E9%80%9F%E5%BC%80%E5%A7%8B.html)                                                                                                                         |
| R3  | 星辰 Agent · 开发指南（节点/Agent/ReAct）             | [https://www.xfyun.cn/doc/spark/Agent03-%E5%BC%80%E5%8F%91%E6%8C%87%E5%8D%97.html](https://www.xfyun.cn/doc/spark/Agent03-%E5%BC%80%E5%8F%91%E6%8C%87%E5%8D%97.html)                                                                                                                         |
| R4  | 星辰 Agent · 应用案例（知识库问答/AI资讯）                 | [https://www.xfyun.cn/doc/spark/Agent05-%E5%BA%94%E7%94%A8%E6%A1%88%E4%BE%8B.html](https://www.xfyun.cn/doc/spark/Agent05-%E5%BA%94%E7%94%A8%E6%A1%88%E4%BE%8B.html)                                                                                                                         |
| R5  | 星辰 Agent · FAQ                              | [https://www.xfyun.cn/doc/spark/Agent06-FAQ.html](https://www.xfyun.cn/doc/spark/Agent06-FAQ.html)                                                                                                                                                                                           |
| R6  | 星辰 Workflow Open API                        | [https://www.iflyaicloud.com/aicloud-sparkbot-doc/Docx/04-Sparkbot%20API%EF%BC%88%E4%B8%93%E4%B8%9A%E7%89%88%EF%BC%89/1.2.9_workflow_api.html](https://www.iflyaicloud.com/aicloud-sparkbot-doc/Docx/04-Sparkbot%20API%EF%BC%88%E4%B8%93%E4%B8%9A%E7%89%88%EF%BC%89/1.2.9_workflow_api.html) |
| R7  | 星火智能体平台 2.0 · 引言（八大维度/ReAct/GraphRAG/Trace） | [https://flames.iflytek.com:2443/agent/docs/guide/manager/1_Introduction.html](https://flames.iflytek.com:2443/agent/docs/guide/manager/1_Introduction.html)                                                                                                                                 |
| R8  | Flames · 快速入门（Agent/Skill/任务链/知识库）          | [https://flames.iflytek.com:2443/agent/docs/guide/manager/3_QuickStart.html](https://flames.iflytek.com:2443/agent/docs/guide/manager/3_QuickStart.html)                                                                                                                                     |
| R9  | Flames · 智能体类型（ReAct/Plan/KB/TOOL/多智能体）     | [https://flames.iflytek.com:2443/agent/docs/guide/manager/5_AIAgent.html](https://flames.iflytek.com:2443/agent/docs/guide/manager/5_AIAgent.html)                                                                                                                                           |
| R10 | Flames · Skill 体系                           | [https://flames.iflytek.com:2443/agent/docs/guide/manager/7_Skill.html](https://flames.iflytek.com:2443/agent/docs/guide/manager/7_Skill.html)                                                                                                                                               |
| R11 | Flames · 智能体会话 OpenAPI                      | [https://flames.iflytek.com:2443/agent/docs/openapi/chat/dialog-agent.html](https://flames.iflytek.com:2443/agent/docs/openapi/chat/dialog-agent.html)                                                                                                                                       |
| R12 | GitHub · iflytek/ifly-spark-agent-mcp       | [https://github.com/iflytek/ifly-spark-agent-mcp](https://github.com/iflytek/ifly-spark-agent-mcp)                                                                                                                                                                                           |
| R13 | GitHub · websdk-java Agent 工作流 SDK          | [https://github.com/iFLYTEK-OP/websdk-java/blob/master/doc/spark/agent.md](https://github.com/iFLYTEK-OP/websdk-java/blob/master/doc/spark/agent.md)                                                                                                                                         |
| R14 | 讯飞 MCP 托管平台（公开入口）                           | [https://mcp.xfyun.cn](https://mcp.xfyun.cn)                                                                                                                                                                                                                                                 |
| R15 | 星火场景智能体用户指南                                 | [https://xinghuo.xfyun.cn/doc/spark-guide/%E5%9C%BA%E6%99%AF%E6%99%BA%E8%83%BD%E4%BD%93.html](https://xinghuo.xfyun.cn/doc/spark-guide/%E5%9C%BA%E6%99%AF%E6%99%BA%E8%83%BD%E4%BD%93.html)                                                                                                   |




### 0.2 合成规则

- **产品名、接口字段、节点类型、错误码**：与 R1–R15 **一致或同义改写**。  
- **项目组名、服务名、QPS、客户化名**：虚构，用于情景题，**不得对外宣称为讯飞内部信息**。  
- **情景案例**：由公开 FAQ/案例 **变形**（如「工作流节点不支持流式」「问答节点需 resume」），叠加 Harness 组排障流程。

---



## 1. 我们负责什么（对齐公开产品矩阵）



### 1.1 科大讯飞公开的两条 Agent 产品线（R1、R7）


| 产品线                     | 公开入口/文档                | 面向谁     | Harness 组关系                                                            |
| ----------------------- | ---------------------- | ------- | ---------------------------------------------------------------------- |
| **讯飞星辰 Agent 开发平台**     | agent.xfyun.cn / R1–R6 | 开发者、ISV | 我们维护 **Workflow Open API 运行时**（`xingchen-api.xf-yun.com`）与 **工作流执行引擎** |
| **星火智能体平台 2.0（Flames）** | flames 文档 / R7–R11     | 政企 GB 端 | 我们维护 **ReAct Runtime、Skill 调度、Trace 审计链路**                             |


公开口号（校招 JD 同源）：**Model + Harness = Agent** —— 基座模型由模型团队交付；**本组交付 Harness**（Loop、记忆、工具、评测、可观测、安全）。

### 1.2 Flames 2.0 八大能力维度（公开，R7）

公开文档将企业级智能体能力归纳为：**基模、信源、技能、知识、记忆、推理、审计、效果**。  
Harness 组主要负责其中 **技能调度、记忆分层、推理循环（ReAct）、审计（Trace）、效果评测** 的工程化。

### 1.3 五类智能体形态（公开，R9）


| 类型            | 公开运行机制                                          | Runtime 模块                    |
| ------------- | ----------------------------------------------- | ----------------------------- |
| 规划型 **ReAct** | LLM 自主选 Skill，Thought-Action-Observation（R7、R9） | `react-loop`                  |
| 规划型 **Plan**  | 用户预定义任务链，按节点执行（R9）                              | `plan-runner`                 |
| **知识型**       | 基于挂载知识库问答（R9）                                   | `kb-retrieval` + GraphRAG（R7） |
| **任务型**       | 预置任务链+工具，用户填参即跑（R9）                             | `workflow-executor`           |
| **多智能体**      | 主 Agent 调度子 Agent（R9）                           | `multi-agent-router`          |


---



## 2. 虚构研发项目：Proj-Atlas（情景题主场景）

> **说明**：Proj-Atlas 为本手册 **虚构** 的 2025–2026 财年重点项目，技术选型与公开接口对齐，用于模拟「企业内部真实迭代」。



### 2.1 项目背景（合成）

某省政务客户通过 **星火智能体平台 2.0** 上线「政策咨询 ReAct 智能体」，峰值会话 1.2 万/日。客户同时要求将部分 **工作流智能体** 以 API 嵌入自有 OA（公开支持 API 发布，R1）。  
**Proj-Atlas** 目标：统一 **Flames 会话链路** 与 **星辰 Workflow API** 的 Harness 层，实现：

- 全链路 `traceId`（公开字段 R11）  
- 工作流 **流式** + **问答节点中断恢复**（公开 R6、R13）  
- ReAct 智能体 **Skill + MCP** 调用审计（公开 R10、R14）  
- Token 预算与 `adjustTokens` 策略（公开 R11 星火 API 参数）



### 2.2 系统边界（合成架构）

```
[客户 OA / 星火 App] 
    → API Gateway（appId 鉴权）
    → Atlas Harness（本组）
         ├─ Session Service（sessionId / chat_id）
         ├─ ReAct Loop（Flames 规划型）
         ├─ Workflow Executor（星辰 flow_id）
         ├─ Tool/MCP Scheduler（含 mcp.xfyun.cn 托管插件，R14）
         ├─ Context & Memory（L0/L1/L2）
         └─ Trace Exporter（合规审计，R7）
    → Model Router（星火 / DeepSeek / Qwen 等，公开多模型 R1、R7）
    → 知识库服务（文档型 + 图谱型 GraphRAG，R7、R9）
```



### 2.3 与公开接口的映射（真实字段）


| 公开接口        | 地址/字段（公开）                                                                                                        | Atlas 内部服务                |
| ----------- | ---------------------------------------------------------------------------------------------------------------- | ------------------------- |
| Workflow 执行 | `POST xingchen-api.xf-yun.com/workflow/v1/chat/completions`，`flow_id`、`parameters.AGENT_USER_INPUT`、`stream`（R6） | `workflow-executor`       |
| Workflow 恢复 | `POST .../workflow/v1/resume`，`event_id`、`event_type`、`content`（R6）                                              | `workflow-resume-handler` |
| Flames 对话   | WS `/openapi/flames/api/v2/chat`，`header.appId/bodyId/traceId`（R11）                                              | `flames-chat-gateway`     |
| MCP 示例      | `IFLY_SPARK_AGENT_*` 环境变量（R12）                                                                                   | `mcp-adapter`             |


公开 Workflow 错误码示例：`20201` 未找到 Flow、`20204` 工作流未发布、`20207` 草稿状态（R6）——Atlas 监控面板均做告警映射。

---



## 3. 公开能力 → 内部工程规范（Harness 约定）



### 3.1 工作流节点（公开分类 R2、R3）

星辰平台公开将节点分为：**基础**（开始/结束/大模型/代码/知识库）、**工具**、**逻辑**（决策/分支/迭代）、**转换**（变量存储/提取/文本拼接）、**消息**等。

**Atlas 附加规范（合成）**：

1. **代码节点**对应公开「代码执行器」沙箱限制：禁止外网、禁止读写本地文件、仅允许已备案 Python 依赖（公开社区文档描述，R3 同类能力）。
2. **工作流节点**嵌套子 flow 时，子 flow **不支持流式输出**（公开 FAQ，R5）——编排时必须在子 flow 末端加 **消息节点** 做流式帧透出。
3. **迭代节点**用于遍历数组，类似 for 循环（公开 FAQ，R5）——Harness 对单次迭代设置 **最大步数** 防死循环。



### 3.2 Agent 智能决策节点与 MCP（公开 R5、R14）

公开 FAQ 说明：

- 工作流中通过 **【Agent 智能决策】节点** 添加插件；  
- MCP 可托管至 **[https://mcp.xfyun.cn](https://mcp.xfyun.cn)**，并在该节点调用；  
- 也可填写外部 MCP 服务地址。

**Atlas 规范（合成）**：生产环境外部 MCP 必须走 **Tool Scheduler** 白名单；单次决策节点插件数遵循平台「不宜过多」原则（公开开发指南建议控制插件数量，R3）。

### 3.3 ReAct 与 Skill（公开 R7、R9、R10）

- **ReAct** 循环：思考 → 调用 Skill/工具 → 观察结果 → 再思考（R7）。  
- **Skill** = Prompt（Markdown）+ 绑定工具（API/MCP）；仅 **规划型 ReAct** 可挂载 Skill（R10）。  
- Flames 支持 **向量 + 图谱 + 同义词** 三路融合检索（R8）；**普通知识库与图谱知识库互斥挂载**（R9）。

**Atlas Context 预算（合成）**：单次 ReAct 循环中，检索片段 + Skill Prompt + 近 4 轮对话合计不超过模型窗口的 70%；超出时按 **先裁 Observation 冗余 → 再裁早期 user 轮** 顺序执行（理念对齐公开 `adjustTokens`，R11）。

### 3.4 Trace 与合规（公开 R7）

公开要求：每次 ReAct 推理与工具调用记录 **Trace**（决策步骤、引用知识、工具入参出参、模型版本）。  
**Atlas（合成）**：Trace 保留 180 天；含 **PII 脱敏** 后供政务客户导出审计报告。

---



## 4. 情景题素材库（RAG 核心 · 请按 `scenario_id` 切片）

> 以下案例均为 **Proj-Atlas 虚构迭代**，但 **故障机理与公开 FAQ/案例一致**。  
> 面试出题时：检索命中某 `scenario_id` → 结合候选人简历生成 **追问式情景题**。

---



### SCN-001｜工作流 API 返回 20204，客户称「昨天还能用」

**背景（合成）**  
政务客户 OA 嵌入工作流 API，周一早高峰全部失败。网关日志：`flow_id` 正确，`error_code=20204`（公开：**工作流未发布**，R6）。

**公开依据**  
FAQ：修改工作流后须 **重新发布**，否则线上仍是旧协议（R5）。错误码表 R6。

**Atlas 排障实录（合成）**  
周五研发在画布新增「知识库节点」调试通过，但只点 **保存** 未点 **发布**。周末客户流量仍打旧版本，周一发布窗口切换后命中未发布校验。

**可出情景题**  

- 「你会如何设计 CI/CD 防止『保存未发布』上线？」  
- 「如何对 20204/20207 做用户侧友好错误提示？」

**期望要点**  
`flow_id`、发布态 vs 草稿；API 与画布版本一致性；灰度发布。

---



### SCN-002｜流式输出中断：用户看到半句后卡住 60s

**背景（合成）**  
「AI 政策摘要」工作流含 **大模型节点 + bing 搜索工具节点**，`stream=true`（R6）。用户反馈流式输出到一半停住，最终超时。

**公开依据**  
FAQ：耗时节点会导致响应超时；可在其 **后加消息节点并打开流式输出**，保证持续有返回帧（R5）。流式定义：按 token 片段持续下发（R5）。

**Atlas 方案（合成）**  
在搜索节点与大模型节点之间插入 **消息节点** 输出「正在检索政策库…」；搜索节点超时从 30s 降为 12s 并走降级模板；Trace 记录 `span=tool_bing_search`。

**可出情景题**  

- 「没有消息节点时，你还会怎样避免『静默超时』？」  
- 「流式场景下如何区分『模型慢』与『工具慢』？」

**期望要点**  
首包延迟、中间帧、工具超时、降级文案、Trace 分段。

---



### SCN-003｜嵌套工作流节点「无输出」

**背景（合成）**  
编排「多部门联办」主 flow，用 **工作流节点** 引用子 flow「材料校验」。联调时子 flow 单独调试正常，嵌套后父 flow 结束节点为空。

**公开依据**  
FAQ：子工作流复杂且输出多时可能超时；**工作流节点不支持流式输出**；若子 flow 含 **问答节点** 则工作流节点不支持输出（R5）。

**Atlas 结论（合成）**  
子 flow 含 **问答节点**（材料补全追问），父 flow 不能同步等待。改为：子 flow 拆为「校验自动流」+ 独立 API 会话处理问答；或父 flow 改用 **Flames ReAct** 处理补全。

**可出情景题**  

- 「何时用工作流嵌套，何时拆成两个 API？」  
- 「问答节点在 API 场景下如何与 resume 配合？」

**期望要点**  
嵌套限制、问答节点、`/workflow/v1/resume`（R6）、event_id。

---



### SCN-004｜问答节点中断后，客户 bot 不会「继续跑」

**背景（合成）**  
工作流含 **问答节点**（公开 FAQ 专章，R5）。OA 集成方只实现了 `chat/completions`，未实现 **resume**。

**公开依据**  
恢复接口：`POST xingchen-api.xf-yun.com/workflow/v1/resume`，必填 `event_id`、`content`；`event_type` 可为 resume/ignore/abort（R6、R13）。

**Atlas 集成规范（合成）**  
SDK 封装 `AgentClient.resume(eventId, content)`（R13）；OA 侧须保存 `event_id` 至工单表；问答节点配置 **对话超时**（公开：可在问答节点设置超时，R5）。

**可出情景题**  

- 「画出 chat → 中断 → resume 的时序图。」  
- 「event_type=abort 在什么业务场景用？」

**期望要点**  
中断态持久化、resume 协议、客户端状态机。

---



### SCN-005｜ReAct 智能体疯狂重复调用同一 Skill

**背景（合成）**  
Flames **规划型 ReAct** 挂载「政策查询」Skill（公开：Skill 含 Prompt+工具，R10）。上线后 Trace 显示同一 Skill 连续调用 7 次，Token 成本飙升。

**公开依据**  
ReAct 范式允许工具失败后换策略再试（R7）；Skill 由模型自主决定调用哪些工具（R10）。

**Atlas 修复（合成）**  

1. Skill Prompt 增加 **停止条件**（「最多 2 次检索，无结果则转人工」）；
2. Harness 侧 **硬规则**：同 Skill 同 session 连续 3 次 → 强制 `wrap_up`；
3. 评测集回归：公开平台强调 **评测中心**（R8）。

**可出情景题**  

- 「模型层 Prompt 约束 vs Harness 硬规则，如何分工？」  
- 「如何用 Trace 做失败聚类？」

**期望要点**  
ReAct 终止条件、成本护栏、评测回归。

---



### SCN-006｜GraphRAG 命中「错误实体」，答非所问

**背景（合成）**  
客户挂载 **图谱知识库**（公开 GraphRAG，R7、R9）。用户问「合肥市人才补贴与某条政策关系」，回答扯到「合肥市某商业综合体」。

**公开依据**  
图谱库支持实体关系与多跳（R7）；同义词库提升行业术语命中（R7）；文档型与图谱型 **互斥挂载**（R9）。

**Atlas 处理（合成）**  
补同义词「新一线人才政策 → 合肥市高层次人才认定」；检索开启 **引用溯源** 供运营审核；对低置信命中触发 **澄清追问**（转入 ReAct follow_up）。

**可出情景题**  

- 「向量检索与 GraphRAG 各适合什么问法？」  
- 「答非所问时，面试中如何设计追问验证候选人『是否真做过 RAG 排障』？」

**期望要点**  
实体歧义、同义词、溯源、澄清策略。

---



### SCN-007｜代码节点在生产报 `ModuleNotFoundError`

**背景（合成）**  
工作流 **代码节点** 在画布测试通过，发布 API 后失败。

**公开依据**  
代码执行器沙箱：不允许外网、不允许读写本地文件、不允许未安装 module（公开社区/开发指南同类描述，R3）；支持依赖包 **白名单**。

**Atlas 流程（合成）**  
测试环境允许「大模型生成代码」；生产走 **依赖备案 PR**；CI 用公开案例同款单测输入跑 **节点级测试**（R4 知识库案例强调变量引用与单点测试）。

**可出情景题**  

- 「为什么画布测试不能代替生产沙箱验证？」  
- 「如何设计代码节点的安全边界？」

**期望要点**  
沙箱三禁、依赖白名单、CI 节点测试。

---



### SCN-008｜MCP 插件在决策节点超时

**背景（合成）**  
工作流 **Agent 智能决策节点** 调用托管在 **mcp.xfyun.cn** 的地图插件（R14）。偶发 504。

**公开依据**  
FAQ：Agent 智能决策节点运行超时的排查思路（R5）；MCP 托管与节点添加方式（R5、R14）。

**Atlas 方案（合成）**  
Tool Scheduler 设置 **单工具 8s 超时**；超时后 ReAct 改调备用「静态 FAQ」Skill；Trace 标记 `tool_status=timeout`。

**可出情景题**  

- 「MCP 与内置 API 插件在超时治理上有何异同？」  
- 「如何向产品解释『失败可恢复』？」

**期望要点**  
超时、降级、Trace、用户可感知反馈。

---



### SCN-009｜多智能体子 Agent 死锁

**背景（合成）**  
**多智能体** 编排（R9）：主 Agent 分发「写材料」「合规审查」两个子 Agent。出现互相等待。

**Atlas 分析（合成）**  
子 Agent 2 等待子 Agent 1 的「完整公文」，子 Agent 1 又等待「审查意见」。Harness 引入 **有向无环** 约束 + 最大调度深度 5。

**可出情景题**  

- 「多 Agent 协作如何做拓扑校验？」  
- 「与公开 Workflow DAG 相比，ReAct 多 Agent 风险在哪？」

**期望要点**  
调度 DAG、深度限制、超时、人工接管。

---



### SCN-010｜政务客户要求「可审计不存全文用户输入」

**背景（合成）**  
客户合规：Trace 可审计，但 **不得存用户原始身份证/手机号**。

**公开依据**  
Trace 记录决策与工具 I/O（R7）；平台三级空间隔离（R7）。

**Atlas 方案（合成）**  
Trace 入库前 **PII 正则脱敏**；原始内容仅存加密对象存储 7 天；报表只出 **哈希摘要 + 决策链**。

**可出情景题**  

- 「审计需求与排障需求如何平衡？」  
- 「脱敏后如何做工具调用正确率评测？」

**期望要点**  
合规、脱敏、Trace 粒度、留存策略。

---



## 5. 公开应用案例变形（教学用情景，R4）

公开案例 **「知识库问答」** 编排：`开始.AGENT_USER_INPUT` → **知识库节点** → **大模型节点**（question + knowledge 两路输入）。  
公开案例 **「AI 资讯」**：`bing 搜索` → **大模型** 规整（question + search_result）。

**Atlas 教学情景（合成）**  
新人把 `knowledge` 变量错绑为 `知识库节点/raw` 而非 `results.content`，导致大模型「编造」。Code Review 要求：所有变量引用必须对照 **变量列表** 文档截图归档（公开开发指南强调变量先声明后引用，R3）。

**可出情景题**  
「变量引用错误如何快速定位？」「知识库检索为空时，工作流应继续还是短路？」

---



## 6. 与校招 JD 能力条目的映射


| JD 要求             | 本手册情景           |
| ----------------- | --------------- |
| Agent Loop / 暂停恢复 | SCN-003、SCN-004 |
| 上下文 / Token 预算    | SCN-005、§3.3    |
| 工具 / MCP / Skills | SCN-005、SCN-008 |
| 评测与可观测            | SCN-005、SCN-010 |
| 错误恢复              | SCN-001–SCN-004 |
| 沙箱与安全             | SCN-007、SCN-010 |


---



## 7. RAG 切片建议（入库元数据）

每条 chunk 建议带：

```json
{
  "doc_type": "scenario | architecture | runbook | reference",
  "scenario_id": "SCN-003",
  "focus": ["workflow", "nested-flow", "resume"],
  "job_family": "agent_harness",
  "public_refs": ["R5", "R6"],
  "difficulty": "mid"
}
```

**检索 query 示例**：`Proj-Atlas 工作流 嵌套 问答节点 无输出` → 应命中 SCN-003。

---



## 8. 版本记录


| 版本       | 日期         | 说明                                                                                                 |
| -------- | ---------- | -------------------------------------------------------------------------------------------------- |
| Demo-0.2 | 2026-08-23 | 全面优化：补充 R1–R15 公开依据；新增 Proj-Atlas 与 10 条情景案例；对齐 Workflow API / ReAct / Skill / MCP / GraphRAG 公开术语 |
| Demo-0.1 | 2026-08-23 | 初版骨架                                                                                               |


---

**免责声明（再次强调）**  
本手册仅供 TalentLens 赛事演示 **情景面试 + 企业知识库 RAG**，所有「内部项目」「客户化名」「服务名」均为合成；公开产品能力以讯飞开放平台及星火智能体平台 **当前公开文档** 为准。