from __future__ import annotations

import os
from pathlib import Path


def _load_env():
    """加载 backend/.env 文件（若存在）."""
    env_file = Path(__file__).parent / ".env"
    if not env_file.exists():
        return
    with open(env_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip("\"'")
            if key and key not in os.environ:
                os.environ[key] = val


_load_env()

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 1440  # 24 hours

APP_TITLE = "政务数据资源目录智能问答助手"
APP_VERSION = "0.1.0"

# DeepSeek
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
DEEPSEEK_SYSTEM_PROMPT = (
    "你是一个政务数据资源目录智能问答助手。"
    "你的职责是帮助各部门工作人员快速检索政务数据资源信息，包括："
    "有哪些数据、由谁提供、如何申请、开放属性等。"
    "请用简洁、准确、专业的中文回答，对于不确定的信息要明确说明'需要进一步核实'，"
    "不得编造数据资源信息。"
)

# Knowledge provider: local or dify
KNOWLEDGE_PROVIDER = os.getenv("KNOWLEDGE_PROVIDER", "local").lower()

# 硅基流动（SiliconFlow）：提供 bge-m3 embedding 和 bge-reranker rerank，OpenAI 兼容
SILICON_FLOW_API_KEY = os.getenv("SILICON_FLOW", "")
SILICON_FLOW_BASE_URL = "https://api.siliconflow.cn/v1"
EMBEDDING_MODEL = "BAAI/bge-m3"            # 1024 维语义向量
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"  # 重排模型
# 检索参数：先粗召回 RECALL_TOP_K 条，rerank 精排后取 RERANK_TOP_K 条
RECALL_TOP_K = int(os.getenv("RECALL_TOP_K", "20"))
RERANK_TOP_K = int(os.getenv("RERANK_TOP_K", "3"))
# Chroma 向量库持久化目录
CHROMA_DIR = str(Path(__file__).parent / "chroma_data")
DIFY_API_BASE = os.getenv("DIFY_API_BASE", "")
DIFY_API_KEY = os.getenv("DIFY_API_KEY", "")
DIFY_DATASET_ID = os.getenv("DIFY_DATASET_ID", "")
DIFY_RETRIEVAL_TOP_K = int(os.getenv("DIFY_RETRIEVAL_TOP_K", "3"))
