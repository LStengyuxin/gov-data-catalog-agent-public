from __future__ import annotations

from io import BytesIO

from docx import Document
from pypdf import PdfWriter

from backend.knowledge.service import CHUNKS, TASKS, _chunk_text, chunk_markdown, get_task


def _docx_bytes(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def _pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


class TestKnowledgeChunking:
    def test_small_document_stays_single_chunk(self):
        assert _chunk_text("short policy", chunk_size=50, overlap=10) == ["short policy"]

    def test_markdown_splits_by_heading_with_section(self):
        """结构感知分块：按 ## 标题切成独立章节，每个 chunk 带章节路径。"""
        text = (
            "# 退换货政策\n\n"
            "## 退货时限\n签收7天内可退。\n\n"
            "## 换货说明\n15天内可换。\n"
        )
        chunks = chunk_markdown(text)

        # 两个 ## 章节 -> 两个 chunk（空壳的 # 标题被过滤）
        assert len(chunks) == 2
        sections = [c["section"] for c in chunks]
        assert "退换货政策 > 退货时限" in sections
        assert "退换货政策 > 换货说明" in sections

    def test_markdown_without_heading_falls_back(self):
        """没有标题的纯文本，退回按字数分块，section 为空。"""
        chunks = chunk_markdown("这是一段没有任何标题的纯文本内容。")
        assert len(chunks) >= 1
        assert all(c["section"] == "" for c in chunks)

    def test_docx_heading_style_becomes_markdown(self):
        """docx 用了 Word 标题样式，提取时应转成 Markdown 标题并保留层级。"""
        from backend.knowledge.service import _extract_docx_text

        document = Document()
        document.add_paragraph("退换货政策", style="Heading 1")
        document.add_paragraph("退货时限", style="Heading 2")
        document.add_paragraph("签收7天内可退。")
        stream = BytesIO()
        document.save(stream)

        text = _extract_docx_text(stream.getvalue())

        assert "# 退换货政策" in text
        assert "## 退货时限" in text
        # 转出层级后，分块能切出带 section 的章节
        chunks = chunk_markdown(text)
        assert any(c["section"] == "退换货政策 > 退货时限" for c in chunks)

    def test_long_document_splits_into_multiple_chunks(self):
        text = "A" * 60 + "\n\n" + "B" * 60 + "\n\n" + "C" * 60

        chunks = _chunk_text(text, chunk_size=80, overlap=10)

        assert len(chunks) > 1
        assert all(len(chunk) <= 80 for chunk in chunks)

    def test_adjacent_chunks_keep_overlap(self):
        text = "0123456789" * 12

        chunks = _chunk_text(text, chunk_size=50, overlap=10)

        assert len(chunks) > 1
        assert chunks[0][-10:] == chunks[1][:10]


class TestKnowledgeUpload:
    def test_upload_success(self, client, auth_headers):
        res = client.post(
            "/api/v1/knowledge/upload",
            files={"file": ("policy.md", b"return policy\nshipping policy", "text/markdown")},
            headers=auth_headers,
        )

        assert res.status_code == 202
        body = res.json()
        assert body["task_id"].startswith("task_embed_")
        assert body["status"] == "processing"

        task = TASKS[body["task_id"]]
        assert task["tenant_id"] == "tenant_01"
        assert task["status"] == "completed"
        assert task["chunk_count"] >= 1
        assert any(chunk["task_id"] == body["task_id"] for chunk in CHUNKS)

    def test_upload_docx_extracts_text(self, client, auth_headers):
        res = client.post(
            "/api/v1/knowledge/upload",
            files={
                "file": (
                    "policy.docx",
                    _docx_bytes("docx return policy content"),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            headers=auth_headers,
        )
        task_id = res.json()["task_id"]

        assert TASKS[task_id]["status"] == "completed"
        assert TASKS[task_id]["chunk_count"] >= 1
        assert any(
            chunk["task_id"] == task_id and "docx return policy content" in chunk["content"]
            for chunk in CHUNKS
        )

    def test_upload_pdf_completes(self, client, auth_headers):
        res = client.post(
            "/api/v1/knowledge/upload",
            files={"file": ("empty.pdf", _pdf_bytes(), "application/pdf")},
            headers=auth_headers,
        )
        task_id = res.json()["task_id"]

        assert TASKS[task_id]["status"] == "completed"
        assert TASKS[task_id]["error"] is None

    def test_upload_requires_auth(self, client):
        res = client.post(
            "/api/v1/knowledge/upload",
            files={"file": ("policy.md", b"return policy", "text/markdown")},
        )

        assert res.status_code == 401
        assert res.json()["detail"]["error"]["code"] == "UNAUTHORIZED"

    def test_task_lookup_is_tenant_scoped(self, client, auth_headers):
        res = client.post(
            "/api/v1/knowledge/upload",
            files={"file": ("policy.md", b"tenant scoped content", "text/markdown")},
            headers=auth_headers,
        )
        task_id = res.json()["task_id"]

        assert get_task(task_id, "tenant_01") is not None
        assert get_task(task_id, "tenant_other") is None

    def test_task_status_success(self, client, auth_headers):
        upload = client.post(
            "/api/v1/knowledge/upload",
            files={"file": ("policy.md", b"return policy", "text/markdown")},
            headers=auth_headers,
        )
        task_id = upload.json()["task_id"]

        res = client.get(f"/api/v1/knowledge/tasks/{task_id}", headers=auth_headers)

        assert res.status_code == 200
        body = res.json()
        assert body["task_id"] == task_id
        assert body["status"] == "completed"
        assert body["chunk_count"] >= 1
        assert body["error"] == ""

    def test_task_status_not_found(self, client, auth_headers):
        res = client.get("/api/v1/knowledge/tasks/task_embed_missing", headers=auth_headers)

        assert res.status_code == 404
        assert res.json()["detail"]["error"]["code"] == "KNOWLEDGE_TASK_NOT_FOUND"

    def test_task_status_requires_auth(self, client):
        res = client.get("/api/v1/knowledge/tasks/task_embed_missing")

        assert res.status_code == 401
        assert res.json()["detail"]["error"]["code"] == "UNAUTHORIZED"
