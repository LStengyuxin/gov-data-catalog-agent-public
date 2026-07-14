from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi import HTTPException

from backend.knowledge import provider
from backend.knowledge.vector_store import embed_text, store_chunk_vector


class TestKnowledgeProvider:
    @pytest.mark.anyio
    async def test_local_provider_is_tenant_scoped(self, monkeypatch):
        monkeypatch.setattr(provider, "KNOWLEDGE_PROVIDER", "local")
        tenant_a = f"tenant_a_{uuid.uuid4().hex[:8]}"
        tenant_b = f"tenant_b_{uuid.uuid4().hex[:8]}"
        store_chunk_vector(
            tenant_id=tenant_a,
            task_id="task_1",
            chunk_id=f"chunk_{uuid.uuid4().hex}",
            content="租户A的退货政策：签收7天内无理由退货",
            embedding=embed_text("租户A的退货政策：签收7天内无理由退货"),
        )
        store_chunk_vector(
            tenant_id=tenant_b,
            task_id="task_2",
            chunk_id=f"chunk_{uuid.uuid4().hex}",
            content="租户B的机密内部资料",
            embedding=embed_text("租户B的机密内部资料"),
        )

        chunks = await provider.retrieve_knowledge(tenant_a, "退货政策")

        # 经过向量检索 + rerank，只要不泄露租户B的资料即为隔离正确
        assert "租户B的机密内部资料" not in chunks

    @pytest.mark.anyio
    async def test_dify_provider_returns_empty_without_config(self, monkeypatch):
        monkeypatch.setattr(provider, "DIFY_API_BASE", "")
        monkeypatch.setattr(provider, "DIFY_API_KEY", "")
        monkeypatch.setattr(provider, "DIFY_DATASET_ID", "")

        chunks = await provider._retrieve_dify_knowledge("policy")

        assert chunks == []

    @pytest.mark.anyio
    async def test_dify_provider_accepts_api_base_with_v1(self, monkeypatch):
        monkeypatch.setattr(provider, "DIFY_API_BASE", "https://api.dify.ai/v1")
        monkeypatch.setattr(provider, "DIFY_API_KEY", "test-key")
        monkeypatch.setattr(provider, "DIFY_DATASET_ID", "dataset_1")
        captured: dict[str, object] = {}

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"records": []}

        class FakeAsyncClient:
            def __init__(self, timeout):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            async def post(self, url, json, headers):
                captured["url"] = url
                return FakeResponse()

        monkeypatch.setattr(provider.httpx, "AsyncClient", FakeAsyncClient)

        await provider._retrieve_dify_knowledge("policy")

        assert captured["url"] == "https://api.dify.ai/v1/datasets/dataset_1/retrieve"

    @pytest.mark.anyio
    async def test_dify_provider_extracts_segments(self, monkeypatch):
        monkeypatch.setattr(provider, "DIFY_API_BASE", "https://dify.example")
        monkeypatch.setattr(provider, "DIFY_API_KEY", "test-key")
        monkeypatch.setattr(provider, "DIFY_DATASET_ID", "dataset_1")
        captured: dict[str, object] = {}

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "records": [
                        {"segment": {"content": " first dify segment "}},
                        {"segment": {"content": "second dify segment"}},
                        {"segment": {"content": ""}},
                    ]
                }

        class FakeAsyncClient:
            def __init__(self, timeout):
                captured["timeout"] = timeout

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            async def post(self, url, json, headers):
                captured["url"] = url
                captured["json"] = json
                captured["headers"] = headers
                return FakeResponse()

        monkeypatch.setattr(provider.httpx, "AsyncClient", FakeAsyncClient)

        chunks = await provider._retrieve_dify_knowledge("policy")

        assert chunks == ["first dify segment", "second dify segment"]
        assert captured["url"] == "https://dify.example/v1/datasets/dataset_1/retrieve"
        assert captured["json"] == {"query": "policy"}
        assert captured["headers"] == {"Authorization": "Bearer test-key"}

    @pytest.mark.anyio
    async def test_dify_provider_exposes_error_body(self, monkeypatch):
        monkeypatch.setattr(provider, "DIFY_API_BASE", "https://dify.example")
        monkeypatch.setattr(provider, "DIFY_API_KEY", "test-key")
        monkeypatch.setattr(provider, "DIFY_DATASET_ID", "dataset_1")

        class FakeResponse:
            text = '{"message":"bad request detail"}'

            def raise_for_status(self):
                request = httpx.Request("POST", "https://dify.example/v1/datasets/dataset_1/retrieve")
                response = httpx.Response(400, request=request, text=self.text)
                raise httpx.HTTPStatusError("bad request", request=request, response=response)

        class FakeAsyncClient:
            def __init__(self, timeout):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            async def post(self, url, json, headers):
                return FakeResponse()

        monkeypatch.setattr(provider.httpx, "AsyncClient", FakeAsyncClient)

        with pytest.raises(HTTPException) as exc:
            await provider._retrieve_dify_knowledge("policy")

        assert exc.value.status_code == 502
        assert "bad request detail" in exc.value.detail

    @pytest.mark.anyio
    async def test_dify_provider_falls_back_to_segments_when_collection_missing(self, monkeypatch):
        monkeypatch.setattr(provider, "DIFY_API_BASE", "https://dify.example")
        monkeypatch.setattr(provider, "DIFY_API_KEY", "test-key")
        monkeypatch.setattr(provider, "DIFY_DATASET_ID", "dataset_1")
        monkeypatch.setattr(provider, "DIFY_RETRIEVAL_TOP_K", 1)

        class FakeResponse:
            def __init__(self, status_code=200, data=None, text=""):
                self.status_code = status_code
                self._data = data or {}
                self.text = text

            def raise_for_status(self):
                if self.status_code >= 400:
                    request = httpx.Request("POST", "https://dify.example/v1/datasets/dataset_1/retrieve")
                    response = httpx.Response(self.status_code, request=request, text=self.text)
                    raise httpx.HTTPStatusError("bad request", request=request, response=response)

            def json(self):
                return self._data

        class FakeAsyncClient:
            def __init__(self, timeout):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            async def post(self, url, json, headers):
                return FakeResponse(400, text="Collection not found")

            async def get(self, url, headers, params=None):
                if url.endswith("/documents"):
                    return FakeResponse(data={
                        "data": [{
                            "id": "doc_1",
                            "display_status": "available",
                        }]
                    })
                return FakeResponse(data={
                    "data": [
                        {
                            "content": "unrelated content",
                            "keywords": [],
                            "enabled": True,
                            "status": "completed",
                        },
                        {
                            "content": "policy answer from segment fallback",
                            "keywords": ["policy"],
                            "enabled": True,
                            "status": "completed",
                        },
                    ]
                })

        monkeypatch.setattr(provider.httpx, "AsyncClient", FakeAsyncClient)

        chunks = await provider._retrieve_dify_knowledge("policy")

        assert chunks == ["policy answer from segment fallback"]
