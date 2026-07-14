from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from io import BytesIO

from openai import AsyncOpenAI

from backend.chat.sessions import get_messages, get_session
from backend.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from backend.exceptions import SessionNotFoundError
from backend.schemas.generated import ReportSummaryRequest, ReportSummaryResponse

REPORTS: dict[str, dict] = {}


def _report_id() -> str:
    return f"rep_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"


def _messages_text(messages: list[dict]) -> str:
    if not messages:
        return "暂无会话消息。"
    return "\n".join(f"{m['role']}: {m['content']}" for m in messages if m.get("content"))


def _mock_summary(messages: list[dict], template_type: str) -> dict:
    content = _messages_text(messages)
    title = "数据资源目录问答总结" if template_type == "customer_service_summary" else "会议纪要报告"
    return {
        "title": title,
        "summary": f"本报告基于当前会话生成，核心内容为：{content[:120]}",
        "key_actions": [
            "跟进客户提出的核心诉求",
            "核对订单、物流或售后处理状态",
            "在约定时间内向客户同步处理结果",
        ],
    }


def _parse_summary(raw: str, messages: list[dict], template_type: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1]).strip()
        if text.startswith("json"):
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return _mock_summary(messages, template_type)

    title = data.get("title")
    summary = data.get("summary")
    key_actions = data.get("key_actions")
    if not isinstance(title, str) or not isinstance(summary, str) or not isinstance(key_actions, list):
        return _mock_summary(messages, template_type)
    actions = [item for item in key_actions if isinstance(item, str)]
    if not actions:
        return _mock_summary(messages, template_type)
    return {"title": title, "summary": summary, "key_actions": actions}


async def _generate_summary(messages: list[dict], template_type: str) -> dict:
    if not DEEPSEEK_API_KEY:
        return _mock_summary(messages, template_type)

    client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
    prompt = (
        "请基于以下问答会话生成结构化报告。只返回 JSON，不要返回 Markdown。"
        "JSON 字段必须为 title、summary、key_actions。"
        f"报告模板类型：{template_type}\n\n"
        f"会话内容：\n{_messages_text(messages)}"
    )
    response = await client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": "你是专业的政务数据目录问答分析助手。"},
            {"role": "user", "content": prompt},
        ],
    )
    raw = response.choices[0].message.content or ""
    return _parse_summary(raw, messages, template_type)


async def create_report_summary(
    tenant_id: str,
    body: ReportSummaryRequest,
) -> ReportSummaryResponse:
    session = get_session(body.session_id, tenant_id)
    if session is None:
        raise SessionNotFoundError()

    template_type = body.template_type.value
    messages = get_messages(body.session_id)
    generated = await _generate_summary(messages, template_type)
    now = datetime.now(timezone.utc)
    report = {
        "tenant_id": tenant_id,
        "session_id": body.session_id,
        "template_type": template_type,
        "report_id": _report_id(),
        "title": generated["title"],
        "summary": generated["summary"],
        "key_actions": generated["key_actions"],
        "created_at": now,
    }
    REPORTS[report["report_id"]] = report
    return ReportSummaryResponse(
        report_id=report["report_id"],
        title=report["title"],
        summary=report["summary"],
        key_actions=report["key_actions"],
        created_at=report["created_at"],
    )


def get_report(report_id: str, tenant_id: str) -> dict | None:
    report = REPORTS.get(report_id)
    if report is None or report["tenant_id"] != tenant_id:
        return None
    return report


def build_report_docx(report: dict) -> BytesIO:
    from docx import Document

    doc = Document()
    doc.add_heading(report["title"], level=1)
    doc.add_paragraph(f"报告 ID：{report['report_id']}")
    doc.add_paragraph(f"会话 ID：{report['session_id']}")
    doc.add_paragraph(f"模板类型：{report['template_type']}")
    doc.add_paragraph(f"生成时间：{report['created_at'].isoformat()}")
    doc.add_heading("摘要", level=2)
    doc.add_paragraph(report["summary"])
    doc.add_heading("待办事项", level=2)
    for action in report["key_actions"]:
        doc.add_paragraph(action, style="List Bullet")

    stream = BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream
