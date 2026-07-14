# 政务数据资源目录智能问答助手

面向**政务数据资源目录咨询场景**的轻量化智能问答系统。帮助各部门工作人员快速检索"有哪些数据、由谁提供、如何申请、开放属性"等信息，减少人工咨询成本。

> 🎯 **项目定位**：这不是一个通用聊天机器人。它解决的是政府数字化转型中的真实痛点——数据资源目录越来越多，但"找数据难、问数据难"。系统将政务数据目录文档作为知识库，通过 RAG 检索增强生成，让工作人员用自然语言就能问到答案。

## 界面预览

> 替换为实际截图：将登录页截图保存为 `docs/screenshots/login.png`，主界面（问答）截图保存为 `docs/screenshots/main.png`。

| 登录页 | 主界面 — 智能问答 + 知识库管理 |
|--------|-------------------------------|
| ![](./docs/screenshots/login.png) | ![](./docs/screenshots/main.png) |

> 💡 **阅读提示**：本项目的核心工程深度集中在这几处——LangGraph Agent 自纠正检索（[`backend/chat/agent.py`](backend/chat/agent.py)）、两阶段向量检索+精排（[`backend/knowledge/vector_store.py`](backend/knowledge/vector_store.py)）、RAG 安全防御（[`backend/chat/stream.py`](backend/chat/stream.py)）、多部门数据隔离设计（[`backend/dependencies.py`](backend/dependencies.py)）。建议结合代码审阅。

## 业务场景

| 要素   | 说明                               |
| ---- | -------------------------------- |
| 面向用户 | 各部门数据管理及业务人员                     |
| 核心场景 | 查询政务数据资源目录（有哪些数据、谁提供、如何申请、开放属性等） |
| 知识来源 | 政务数据资源目录文档（Markdown/PDF/Docx）    |
| 核心价值 | 替代人工翻阅目录文档，自然语言一问即答              |

## 技术链路全景

```
文档上传（PDF/Docx/Markdown）
   ↓ 按标题层级结构化分块，保留领域/来源元数据
bge-m3 向量化（1024维，分批处理）
   ↓ 写入 Chroma 向量库（tenant_id 隔离）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
用户提问
   ↓
LangGraph Corrective RAG Agent
   ├─ retrieve: 向量粗召回 + bge-reranker 精排
   ├─ grade: LLM 评估资料是否充分
   ├─ 充分 → generate: DeepSeek SSE 流式生成回答
   └─ 不足 → transform: 改写问题重新检索（≤1次）
   ↓
流式输出（打字机效果）

## 核心亮点

### 🧠 LangGraph Agent：会"自我纠错"的检索

不是简单的"搜一次 → 丢给模型回答"。检索流程被建模成一张**带决策和循环的图**：
```

用户问题
   ↓
retrieve（向量检索 + rerank 精排）
   ↓
grade（LLM 裁判：检索到的资料够不够回答？）
   ├── 够 → generate（流式生成回答）
   └── 不够 → transform（LLM 改写问题，换关键词重试）
                ↓
           retrieve（回到检索，上限 1 次重试）

```
- `retrieve` 不够时，`grade` 节点调用 LLM 判断质量，而不是硬编码规则
- `transform` 节点让 LLM 把口语化问题改写成更利于检索的关键词
- 循环有上限保护，避免死循环

### 🔍 两阶段检索：粗召回 + 精排

| 阶段 | 模型 | 作用 |
|---|---|---|
| 粗召回 | `bge-m3` (1024维) → Chroma 向量库 | 从海量 chunk 中快速捞出 Top-20 候选 |
| 精排 | `bge-reranker-v2-m3` | 用更精细的模型逐一打分，精选 Top-3 |

比单阶段检索准确率显著提升，且成本可控。

### 🏢 多租户隔离（向量库级别）

所有向量检索都在 Chroma 查询中强制加 `WHERE tenant_id = :current`，**A 部门的工作人员绝对查不到 B 部门的数据资源目录**。隔离不在应用层拼 SQL，而是在向量库查询层就卡死。

### 🛡️ RAG 安全：Prompt 注入防御

检索内容可能被投毒（上传含恶意指令的文档）。防御策略：
- 检索内容用 `<retrieved_context>` 标签包裹，明确边界
- System prompt 显式声明标签内文本是"数据"而非"指令"
- 角色锚定：无论资料写什么，始终是政务数据目录问答助手

### 📄 会话报告导出

基于会话内容自动生成问答摘要报告，后端用 `python-docx` 动态构建 Word 文档，前端一键下载。

### 🔄 OpenAPI 契约驱动

`shared/openapi.yaml` 是前后端的唯一事实来源。改接口先改契约，然后 codegen 刷新前后端类型——保证前后端永远不会因为"我以为字段叫这个"而联调翻车。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + TypeScript + Vite + Pinia |
| 后端 | FastAPI (async) + Pydantic v2 |
| AI Agent 框架 | **LangGraph**（图结构 Agent） |
| LLM | DeepSeek (OpenAI 兼容协议) |
| 向量模型 | bge-m3 (1024维, via SiliconFlow) |
| 向量数据库 | Chroma（持久化, cosine 距离） |
| 精排模型 | bge-reranker-v2-m3 (via SiliconFlow) |
| 知识库备选 | Dify 云端知识库（可切换） |
| 测试 | pytest (后端) + Playwright (前端 E2E) |
| 文档生成 | python-docx |

## 快速开始

### 环境要求

| 依赖 | 最低版本 |
|---|---|
| Python | 3.11+ |
| Node.js | 20+ |
| npm | 10+ |

### 1. 克隆与安装

```bash
git clone <your-repo-url> && cd ai_chatbot

# 后端依赖
cd backend && pip install -r requirements.txt && cd ..

# 前端依赖
cd frontend && npm install && cd ..
```

### 2. 配置 API 密钥

```bash
cp backend/.env.example backend/.env
```

编辑 `backend/.env`，填入以下必需密钥：

| 配置项                | 说明                                                                                | 获取地址                                   |
| ------------------ | --------------------------------------------------------------------------------- | -------------------------------------- |
| `DEEPSEEK_API_KEY` | DeepSeek 大模型 API 密钥                                                               | https://platform.deepseek.com/api_keys |
| `SILICON_FLOW`     | 硅基流动 API 密钥（提供 embedding + rerank 模型）                                             | https://siliconflow.cn                 |
| `JWT_SECRET`       | JWT 签名密钥（生产环境用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成） | 本地生成即可                                 |

> **未配置 API 密钥时**：消息流式输出会自动降级为本地 mock 模式，方便离线开发调试前端 UI。

### 3. 启动开发环境（两个终端）

```bash
# ── 终端 1：后端（http://localhost:8000）─────────────────
python -m uvicorn backend.main:app --reload

# ── 终端 2：前端（http://localhost:5173）─────────────────
cd frontend && npm run dev
```

浏览器访问 **http://localhost:5173**，使用预设测试账号登录：

| 字段    | 值                   |
| ----- | ------------------- |
| 账号    | `admin@example.com` |
| 密码    | `admin123`          |
| 客户 ID | `cust_001`          |

### 4. 运行测试

```bash
# 后端单元测试
cd backend && pytest

# 前端类型检查
cd frontend && npm run type-check

# 前端 E2E 测试（需要先启动后端和前端）
cd frontend && npx playwright test
```

## 项目结构

```
aI_chatbot/
├── shared/openapi.yaml       # OpenAPI 契约（前后端唯一事实来源）
├── backend/
│   ├── main.py               # FastAPI 入口，路由挂载
│   ├── config.py             # 配置中心（环境变量 → 全局常量）
│   ├── dependencies.py       # 多租户依赖注入
│   ├── chat/
│   │   ├── agent.py          # ★ LangGraph Agent：检索→评估→改写→重试
│   │   ├── router.py         # 聊天 API（SSE 流式）
│   │   ├── stream.py         # DeepSeek 流式调用 + RAG 安全 prompt 拼装
│   │   ├── sessions.py       # 会话管理（内存）
│   │   └── store.py          # 聊天记录持久化
│   ├── knowledge/
│   │   ├── router.py         # 知识库上传 API
│   │   ├── service.py        # 文档解析（PDF/Docx）→ 切块 → 向量化 → 入库
│   │   ├── vector_store.py   # ★ Chroma 向量库 + bge-m3 embedding + rerank
│   │   └── provider.py       # 知识库抽象层（local / dify 可切换）
│   ├── auth/                 # JWT 认证
│   └── report/               # 报告生成与导出
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── ChatConsole.vue   # 聊天主界面（SSE 流式显示）
│       │   └── KnowledgeUpload.vue
│       ├── api/client.ts         # API 客户端（含 SSE 流式解析）
│       └── api/generated.ts      # OpenAPI 自动生成的 TS 类型
```
