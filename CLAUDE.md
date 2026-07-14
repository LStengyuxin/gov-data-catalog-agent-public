# 项目规范 (政务数据资源目录智能问答助手)

## 1. 目录结构与唯一事实来源 (SSOT)

- `/shared`: `shared/openapi.yaml` 是前后端交互的唯一事实来源（包含 RAG 和报告导出接口）。
- `/backend`: FastAPI 后端。数据模型与 API 响应必须与契约严格对齐。
- `/frontend`: Vue 3 + TypeScript 前端。API 自动生成。

## 2. 核心架构与技术栈约束

- **多租户 RAG 隔离**: 使用 Chroma 向量库 + bge-m3 embedding，所有向量检索在 Chroma query 中强制传入 `where={"tenant_id": tenant_id}`，绝对禁止跨租户知识污染！
- **异步耗时任务**: 文件解析（PyPDF/Docx）与向量化化过程，必须使用 FastAPI 的 `BackgroundTasks` 或 Celery 异步执行，严禁阻塞主线程。
- **Docx 文件构建**: 使用 `python-docx` 库在后端动态构建段落、表格与样式，严禁生成损坏的 xml。前端通过 Axios 接收 `blob` 对象并触发浏览器下载。

## 3. 核心开发工作流

1. 修改 `shared/openapi.yaml` 契约 $\rightarrow$ 2. 运行 Codegen 命令刷新类型 $\rightarrow$ 3. 前后端实现业务。

## 4. 常用命令工具箱

### 4.1 契约代码生成

- 刷新后端 Pydantic: `cd backend && python -m datamodel_code_generator --input ../shared/openapi.yaml --output app/schemas/generated.py`
- 刷新前端 TS 类型: `cd frontend && npx openapi-typescript ../shared/openapi.yaml -o src/api/generated.ts`

### 4.2 后端新增依赖与命令

- 依赖：`fastapi`, `pydantic`, `chromadb`, `langgraph`, `langchain-openai`, `python-docx`, `openai`, `httpx`
- 启动服务: `cd backend && python -m uvicorn backend.main:app --reload`

### 4.3 前端新增流式/下载命令

- 文件下载处理：调用 Axios 时必须指定 `responseType: 'blob'`。

## 目录结构

- `/backend`: FastAPI 后端代码
- `/frontend`: Vue 3 + TypeScript + Vite 前端代码

## 后端规范 (FastAPI)

- 必须使用异步编程 (`async def`) 处理路由和数据库操作。
- 所有数据请求和响应必须通过 Pydantic v2 模型进行严格定义。
- 多租户隔离：必须通过 `Depends(get_current_tenant)` 依赖注入来获取当前租户上下文，严禁在路由中手动解析租户 ID。
- DeepSeek 接入：使用 `openai` 官方 Python SDK（配置 base_url="https://api.deepseek.com"），流式输出必须使用 `AsyncOpenAI`。

## 前端规范 (Vue 3 + TS)

- 必须使用 Composition API 与 `<script setup>` 语法。
- 状态管理使用 Pinia，网络请求使用 Axios，SSE对接大模型流式对话。
- 严格开启 TypeScript `strict` 模式，严禁使用 `any` 类型。

## 常用命令

> **Windows（PowerShell / CMD）**：以下命令均在项目根目录下执行。

| 操作     | 命令                                            |
| ------ | --------------------------------------------- |
| 后端启动   | `python -m uvicorn backend.main:app --reload` |
| 后端测试   | `cd backend && pytest`                        |
| 前端启动   | `cd frontend && npm run dev`                  |
| 前端类型检查 | `cd frontend && npm run type-check`           |

**全栈开发（需同时开两个终端）：**

```
# 终端 1 — 后端 http://localhost:8000
python -m uvicorn backend.main:app --reload

# 终端 2 — 前端 http://localhost:5173 (/api 代理到 8000)
cd frontend && npm run dev
```

浏览器访问 `http://localhost:5173` 即可。