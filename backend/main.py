from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.auth.router import router as auth_router
from backend.chat.router import router as chat_router
from backend.config import APP_TITLE, APP_VERSION
from backend.knowledge.router import router as knowledge_router
from backend.report.router import router as report_router

app = FastAPI(title=APP_TITLE, version=APP_VERSION)

# 允许前端跨域访问（前后端独立部署时需要）。SSE 流式接口直连后端、
# 绕过 dev 代理的缓冲，就依赖这个 CORS 放行。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1/auth")
app.include_router(chat_router, prefix="/api/v1/chat")
app.include_router(knowledge_router, prefix="/api/v1/knowledge")
app.include_router(report_router, prefix="/api/v1/reports")
