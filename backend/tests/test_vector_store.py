from __future__ import annotations

import uuid

import pytest

from backend.knowledge.vector_store import (
    embed_text,
    similarity_search,
    store_chunk_vector,
)


class TestVectorStore:
    def test_embed_text_returns_semantic_vector(self):
        """真 embedding：返回 bge-m3 的 1024 维语义向量。"""
        vec = embed_text("return policy")
        assert isinstance(vec, list)
        assert len(vec) == 1024

    def test_similarity_search_is_tenant_scoped(self):
        """多租户隔离（头号风险）：A 租户检索不到 B 租户的资料。

        用随机 tenant_id 避免和已有数据串台（Chroma 是持久化的）。
        """
        tenant_a = f"tenant_a_{uuid.uuid4().hex[:8]}"
        tenant_b = f"tenant_b_{uuid.uuid4().hex[:8]}"

        store_chunk_vector(
            tenant_id=tenant_a,
            task_id="task_1",
            chunk_id=f"chunk_{uuid.uuid4().hex}",
            content="租户A的退货政策：7天无理由退货",
            embedding=embed_text("租户A的退货政策：7天无理由退货"),
        )
        store_chunk_vector(
            tenant_id=tenant_b,
            task_id="task_2",
            chunk_id=f"chunk_{uuid.uuid4().hex}",
            content="租户B的机密政策",
            embedding=embed_text("租户B的机密政策"),
        )

        results = similarity_search(tenant_a, "退货政策", limit=10)

        # 检索到的每一条都必须属于租户A，绝不能出现租户B的数据
        assert len(results) >= 1
        assert all(r["tenant_id"] == tenant_a for r in results)


@pytest.mark.skip(reason="需要联网调用硅基流动 API，CI 环境按需开启")
class TestVectorStoreOffline:
    """占位：说明上面的测试依赖外部 embedding API。

    真实项目中会用 mock 或本地小模型让测试离线可跑 —— 这是后续可优化点。
    """
    pass


class TestEmbeddingBatching:
    """embedding 分批：大文档产生大量 chunk 时，必须分批调用避免超限。"""

    def test_splits_into_batches(self, monkeypatch):
        from backend.knowledge import vector_store

        calls: list[int] = []

        def fake_batch(texts):
            calls.append(len(texts))
            return [[0.0] * 1024 for _ in texts]  # 假向量，不联网

        monkeypatch.setattr(vector_store, "_embed_batch", fake_batch)
        monkeypatch.setattr(vector_store, "EMBED_BATCH_SIZE", 64)

        result = vector_store.embed_texts([f"chunk {i}" for i in range(150)])

        # 150 条 / 每批 64 -> 3 批：64 + 64 + 22
        assert calls == [64, 64, 22]
        assert len(result) == 150

    def test_empty_returns_empty(self, monkeypatch):
        from backend.knowledge import vector_store

        # 空输入不应发起任何请求
        def fail_batch(texts):
            raise AssertionError("空输入不该调用 API")

        monkeypatch.setattr(vector_store, "_embed_batch", fail_batch)
        assert vector_store.embed_texts([]) == []
