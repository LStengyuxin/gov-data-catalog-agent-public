"""向量存储与检索：真 embedding（bge-m3）+ Chroma 向量库 + rerank（bge-reranker）。

替代了原来的假 16 维 embedding + 内存 list。检索链路：
    问题 → bge-m3 向量 → Chroma 粗召回 top-K → bge-reranker 精排 → top-N
"""
from __future__ import annotations

import httpx

from backend.config import (
    CHROMA_DIR,
    EMBEDDING_MODEL,
    RERANK_MODEL,
    SILICON_FLOW_API_KEY,
    SILICON_FLOW_BASE_URL,
)


# ── Embedding：调硅基流动 bge-m3，把文本转成 1024 维语义向量 ──────────

# 单次 embedding 请求的最大条数。几千页文档会产生上万 chunk，
# 一次全发会超限/超时，必须分批。64 是速度和稳定的平衡点。
EMBED_BATCH_SIZE = 64


def embed_text(text: str) -> list[float]:
    """把一段文本转成语义向量。意思相近的文本，向量距离也近。"""
    return embed_texts([text])[0]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量 embedding，自动分批：把大列表切成每批 EMBED_BATCH_SIZE 条，
    逐批请求 API，再把结果按原顺序拼接。这样上万条 chunk 也能稳稳处理。"""
    if not texts:
        return []
    result: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start:start + EMBED_BATCH_SIZE]
        result.extend(_embed_batch(batch))
    return result


def _embed_batch(texts: list[str]) -> list[list[float]]:
    """对一批文本发一次 embedding 请求（批大小已由调用方控制）。"""
    response = httpx.post(
        f"{SILICON_FLOW_BASE_URL}/embeddings",
        headers={"Authorization": f"Bearer {SILICON_FLOW_API_KEY}"},
        json={"model": EMBEDDING_MODEL, "input": texts},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()["data"]
    # 按 index 排序，确保顺序和输入一致
    data.sort(key=lambda item: item["index"])
    return [item["embedding"] for item in data]


# ── Chroma 向量库：持久化存储，内置高效检索 ──────────────────────────

_client = None
_collection = None


def _get_collection():
    """懒加载 Chroma collection（持久化到 CHROMA_DIR）。"""
    global _client, _collection
    if _collection is None:
        import chromadb

        _client = chromadb.PersistentClient(path=CHROMA_DIR)
        # 关闭 Chroma 自带的 embedding 函数——我们自己用 bge-m3 算好再传进去
        _collection = _client.get_or_create_collection(
            name="knowledge",
            metadata={"hnsw:space": "cosine"},  # 用余弦距离
        )
    return _collection


def store_chunk_vector(
    tenant_id: str,
    task_id: str,
    chunk_id: str,
    content: str,
    embedding: list[float],
    extra_metadata: dict | None = None,
) -> None:
    """把一个 chunk 的向量存进 Chroma。tenant_id/task_id 存进 metadata，
    检索时可按租户过滤，实现多租户隔离。extra_metadata 可带来源文件、
    章节等溯源信息。"""
    collection = _get_collection()
    metadata = {"tenant_id": tenant_id, "task_id": task_id}
    if extra_metadata:
        # 只保留非空值（Chroma 不接受 None）
        metadata.update({k: v for k, v in extra_metadata.items() if v})
    collection.add(
        ids=[chunk_id],
        embeddings=[embedding],
        documents=[content],
        metadatas=[metadata],
    )


def similarity_search(tenant_id: str, query: str, limit: int = 20) -> list[dict]:
    """向量粗召回：拿 query 的向量在 Chroma 里按余弦距离找最近的 limit 条。

    where 条件按 tenant_id 过滤 —— 这就是多租户隔离，A 租户查不到 B 租户的资料。
    """
    collection = _get_collection()
    query_embedding = embed_text(query)
    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=limit,
        where={"tenant_id": tenant_id},
    )

    docs = result.get("documents", [[]])[0]
    ids = result.get("ids", [[]])[0]
    metas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    return [
        {
            "tenant_id": meta.get("tenant_id"),
            "task_id": meta.get("task_id"),
            "chunk_id": cid,
            "content": doc,
            "score": 1 - dist,  # 余弦距离转相似度（越大越相关）
        }
        for cid, doc, meta, dist in zip(ids, docs, metas, distances)
    ]


# ── Rerank：调 bge-reranker，对粗召回结果精排 ────────────────────────

def rerank(query: str, documents: list[str], top_n: int = 3) -> list[dict]:
    """用 bge-reranker 对候选文档按与 query 的相关度重排，返回 top_n。

    向量检索是粗召回（快但不够准），rerank 用更精细的模型给每个候选和
    问题算相关度，把真正相关的顶上去。返回 [{index, content, score}, ...]。
    """
    if not documents:
        return []
    response = httpx.post(
        f"{SILICON_FLOW_BASE_URL}/rerank",
        headers={"Authorization": f"Bearer {SILICON_FLOW_API_KEY}"},
        json={
            "model": RERANK_MODEL,
            "query": query,
            "documents": documents,
            "top_n": top_n,
        },
        timeout=30,
    )
    response.raise_for_status()
    results = response.json()["results"]
    return [
        {
            "index": item["index"],
            "content": documents[item["index"]],
            "score": item["relevance_score"],
        }
        for item in results
    ]
