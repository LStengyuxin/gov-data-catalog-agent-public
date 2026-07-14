from __future__ import annotations

import httpx
from fastapi import HTTPException

from backend.config import (
    DIFY_API_BASE,
    DIFY_API_KEY,
    DIFY_DATASET_ID,
    DIFY_RETRIEVAL_TOP_K,
    KNOWLEDGE_PROVIDER,
    RECALL_TOP_K,
    RERANK_TOP_K,
)
from backend.knowledge.vector_store import rerank, similarity_search


async def retrieve_knowledge(tenant_id: str, query: str) -> list[str]:
    if KNOWLEDGE_PROVIDER == "dify":
        return await _retrieve_dify_knowledge(query)
    return _retrieve_local_knowledge(tenant_id, query)


def _retrieve_local_knowledge(tenant_id: str, query: str) -> list[str]:
    """本地检索：向量粗召回 top-K，再用 rerank 精排取 top-N。"""
    # ① 粗召回：向量检索多捞一些候选（宁多勿漏）
    candidates = similarity_search(tenant_id, query, limit=RECALL_TOP_K)
    if not candidates:
        return []
    # ② 精排：rerank 从候选里精选最相关的几条
    contents = [c["content"] for c in candidates]
    reranked = rerank(query, contents, top_n=RERANK_TOP_K)
    return [item["content"] for item in reranked]


async def _retrieve_dify_knowledge(query: str) -> list[str]:
    if not DIFY_API_BASE or not DIFY_API_KEY or not DIFY_DATASET_ID:
        return []

    api_base = DIFY_API_BASE.rstrip("/")
    if not api_base.endswith("/v1"):
        api_base = f"{api_base}/v1"
    url = f"{api_base}/datasets/{DIFY_DATASET_ID}/retrieve"
    payload = {"query": query}
    headers = {"Authorization": f"Bearer {DIFY_API_KEY}"}

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(url, json=payload, headers=headers)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            if "Collection not found" in exc.response.text:
                return await _retrieve_dify_segments(client, api_base, headers, query)
            raise HTTPException(
                status_code=502,
                detail=f"Dify 知识库检索失败: {exc.response.text}",
            ) from exc
        data = response.json()

    chunks: list[str] = []
    for record in data.get("records", []):
        segment = record.get("segment") or {}
        content = segment.get("content")
        if isinstance(content, str) and content.strip():
            chunks.append(content.strip())
    return chunks


async def _retrieve_dify_segments(
    client: httpx.AsyncClient,
    api_base: str,
    headers: dict[str, str],
    query: str,
) -> list[str]:
    documents_url = f"{api_base}/datasets/{DIFY_DATASET_ID}/documents"
    documents_response = await client.get(documents_url, headers=headers, params={"limit": 100})
    documents_response.raise_for_status()
    documents = documents_response.json().get("data", [])

    segments: list[dict] = []
    for document in documents:
        if document.get("display_status") != "available":
            continue
        document_id = document.get("id")
        if not document_id:
            continue
        segments_url = f"{api_base}/datasets/{DIFY_DATASET_ID}/documents/{document_id}/segments"
        segments_response = await client.get(segments_url, headers=headers, params={"limit": 100})
        segments_response.raise_for_status()
        segments.extend(segments_response.json().get("data", []))

    scored = [
        (segment, _score_segment(query, segment))
        for segment in segments
        if segment.get("enabled") and segment.get("status") == "completed"
    ]
    scored.sort(key=lambda item: item[1], reverse=True)

    chunks: list[str] = []
    for segment, _score in scored[:DIFY_RETRIEVAL_TOP_K]:
        content = segment.get("content")
        if isinstance(content, str) and content.strip():
            chunks.append(content.strip())
    return chunks


def _score_segment(query: str, segment: dict) -> int:
    content = str(segment.get("content") or "").lower()
    keywords = " ".join(str(keyword).lower() for keyword in segment.get("keywords") or [])
    normalized_query = query.lower().strip()
    if not normalized_query:
        return 0

    score = 0
    if normalized_query in content:
        score += 100
    for char in set(normalized_query):
        if char.strip() and char in content:
            score += 1
        if char.strip() and char in keywords:
            score += 3
    return score
