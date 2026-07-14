from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from io import BytesIO

from backend.knowledge.vector_store import embed_texts, store_chunk_vector

TASKS: dict[str, dict] = {}
CHUNKS: list[dict] = []


def create_upload_task(tenant_id: str, filename: str, content: bytes) -> dict:
    task_id = f"task_embed_{uuid.uuid4().hex[:12]}"
    TASKS[task_id] = {
        "task_id": task_id,
        "tenant_id": tenant_id,
        "filename": filename,
        "status": "processing",
        "created_at": datetime.now(timezone.utc),
        "chunk_count": 0,
        "error": None,
    }
    return {"task_id": task_id, "status": "processing", "content": content}


def process_upload_task(task_id: str, content: bytes) -> None:
    task = TASKS[task_id]
    try:
        text = _extract_text(task["filename"], content)
        # 结构化分块：按 Markdown 标题切，每个 chunk 带 section 章节路径
        chunk_items = chunk_markdown(text)
        contents = [c["content"] for c in chunk_items]
        # 批量 embedding：所有 chunk 一次请求算完向量，避免逐个网络往返
        embeddings = embed_texts(contents) if contents else []
        for index, (item, embedding) in enumerate(zip(chunk_items, embeddings)):
            chunk_id = f"chunk_{uuid.uuid4().hex[:12]}"
            CHUNKS.append({
                "tenant_id": task["tenant_id"],
                "task_id": task_id,
                "chunk_id": chunk_id,
                "index": index,
                "content": item["content"],
                "section": item["section"],
                "created_at": datetime.now(timezone.utc),
            })
            store_chunk_vector(
                tenant_id=task["tenant_id"],
                task_id=task_id,
                chunk_id=chunk_id,
                content=item["content"],
                embedding=embedding,
                # 溯源元数据：来源文件 + 章节路径
                extra_metadata={
                    "source_file": task["filename"],
                    "section": item["section"],
                },
            )
        task["chunk_count"] = len(chunk_items)
        task["status"] = "completed"
    except Exception as exc:
        task["status"] = "failed"
        task["error"] = str(exc)


def get_task(task_id: str, tenant_id: str) -> dict | None:
    task = TASKS.get(task_id)
    if task is None or task["tenant_id"] != tenant_id:
        return None
    return task


def _extract_text(filename: str, content: bytes) -> str:
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix in {"md", "txt"}:
        return content.decode("utf-8", errors="ignore")
    if suffix == "docx":
        return _extract_docx_text(content)
    if suffix == "pdf":
        return _extract_pdf_text(content)
    return content.decode("utf-8", errors="ignore")


def _extract_docx_text(content: bytes) -> str:
    """从 docx 提取文本。若作者规范使用了 Word 标题样式（Heading 1/2/...），
    转成 Markdown 的 #/##/... 以保留层级；否则按普通段落处理。

    这体现了一个真相：docx 能否转出层级，取决于作者有没有用真样式 ——
    手动加粗放大字体伪装的"标题"，这里读不到，会退化成纯文本。
    """
    from docx import Document

    document = Document(BytesIO(content))
    lines: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name or "") if paragraph.style else ""
        # Word 的 "Heading 1" / "标题 1" 等样式 -> Markdown 标题
        level = _heading_level_from_style(style)
        if level:
            lines.append("#" * level + " " + text)
        else:
            lines.append(text)
    return "\n".join(lines)


def _heading_level_from_style(style_name: str) -> int:
    """从 Word 段落样式名解析标题层级；不是标题样式返回 0。

    兼容英文 'Heading 1' 和中文 '标题 1'。
    """
    name = style_name.strip().lower()
    for prefix in ("heading ", "标题 ", "标题"):
        if name.startswith(prefix.lower()):
            tail = name[len(prefix):].strip()
            if tail.isdigit():
                return min(int(tail), 6)
    return 0


def _extract_pdf_text(content: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(content))
    parts = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(part.strip() for part in parts if part.strip())


def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    normalized = "\n\n".join(
        part.strip()
        for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n"))
        if part.strip()
    )
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    overlap = max(0, min(overlap, chunk_size - 1))
    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        hard_end = min(start + chunk_size, len(normalized))
        end = hard_end
        if hard_end < len(normalized):
            boundary = normalized.rfind("\n\n", start, hard_end)
            if boundary >= start + max(chunk_size // 2, 1):
                end = boundary

        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(normalized):
            break

        next_start = max(end - overlap, 0)
        if next_start <= start:
            next_start = end
        while next_start < len(normalized) and normalized[next_start].isspace():
            next_start += 1
        start = next_start

    return chunks


# ── 结构感知分块：按 Markdown 标题切，每个 chunk 带章节路径元数据 ──────

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def chunk_markdown(text: str, max_chars: int = 1000) -> list[dict]:
    """按 Markdown 标题（#/##/###...）把文档切成结构化 chunk。

    返回 [{"content": 章节正文（含标题）, "section": "父标题 > 子标题"}]。
    每个 chunk 是一个完整章节，语义不串味，且带章节路径便于溯源。

    对没有任何标题的纯文本，退回按字数切（复用 _chunk_text），section 为空。
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")

    # 没有任何标题 -> 退回按字数分块（兜底，保证 txt/无结构文档也能用）
    if not any(_HEADING_RE.match(line) for line in lines):
        return [{"content": c, "section": ""} for c in _chunk_text(text)]

    chunks: list[dict] = []
    heading_stack: list[tuple[int, str]] = []  # [(层级, 标题), ...] 记录当前章节路径
    buffer: list[str] = []                     # 当前章节累积的正文行

    def flush():
        """把当前 buffer 收尾成一个 chunk。跳过只有标题、没有实质正文的空壳。"""
        body = "\n".join(buffer).strip()
        if not body:
            return
        # 去掉所有标题行后，若没有剩余正文，说明是空壳标题，不值得单独成 chunk
        non_heading = [ln for ln in body.split("\n") if not _HEADING_RE.match(ln)]
        if not "".join(non_heading).strip():
            return
        section = " > ".join(title for _level, title in heading_stack)
        chunks.append({"content": body, "section": section})

    for line in lines:
        match = _HEADING_RE.match(line)
        if match:
            # 遇到新标题：先把上一节收尾
            flush()
            buffer = [line]  # 新章节的正文从标题这行开始（保留标题在正文里）
            level = len(match.group(1))       # # 的个数 = 标题层级
            title = match.group(2).strip()
            # 维护标题栈：弹出所有同级或更深的标题，再压入当前标题
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
        else:
            buffer.append(line)

    flush()  # 最后一节收尾

    # 超长章节再按字数二次切分（防止单个章节过大）
    result: list[dict] = []
    for chunk in chunks:
        if len(chunk["content"]) <= max_chars:
            result.append(chunk)
        else:
            for sub in _chunk_text(chunk["content"], chunk_size=max_chars):
                result.append({"content": sub, "section": chunk["section"]})
    return result
