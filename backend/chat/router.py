from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from backend.chat.sessions import (
    add_message,
    create_session,
    get_messages,
    get_session,
)
from backend.chat.agent import run_retrieval_agent
from backend.chat.store import get_chat_history
from backend.chat.stream import _sse_event, stream_chat
from backend.dependencies import TenantContext, get_current_tenant
from backend.exceptions import SessionNotFoundError
from backend.schemas.generated import (
    ChatHistoryResponse,
    ChatMessage,
    CreateSessionRequest,
    PaginationMeta,
    SessionResponse,
    StreamRequest,
)

router = APIRouter(tags=["chat"])


@router.get("/_ping_sse")
async def ping_sse() -> StreamingResponse:
    """验证 SSE 管道是否畅通。"""
    async def gen():
        for i in range(5):
            yield _sse_event({"type": "chunk", "content": f"ping{i}", "message_id": "test"})
        yield _sse_event({"type": "done", "message_id": "test"})

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/history", response_model=ChatHistoryResponse)
async def history(
    customer_id: str = Query(..., description="客户唯一标识"),
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数（上限 100）"),
    tenant: TenantContext = Depends(get_current_tenant),
) -> dict:
    messages, total = get_chat_history(
        tenant_id=tenant.tenant_id,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )

    return {
        "data": [ChatMessage(**m) for m in messages],
        "meta": PaginationMeta(page=page, page_size=page_size, total=total),
    }


@router.post(
    "/sessions", response_model=SessionResponse, status_code=201
)
async def new_session(
    body: CreateSessionRequest,
    tenant: TenantContext = Depends(get_current_tenant),
) -> dict:
    return create_session(
        tenant_id=tenant.tenant_id, customer_id=body.customer_id
    )


@router.post("/sessions/{session_id}/stream")
async def stream(
    session_id: str,
    body: StreamRequest,
    tenant: TenantContext = Depends(get_current_tenant),
) -> StreamingResponse:
    session = get_session(session_id, tenant.tenant_id)
    if session is None:
        raise SessionNotFoundError()

    # 先持久化用户消息，再生成 AI 回复的 message_id
    add_message(session_id, "user", body.content)
    ai_msg_id = add_message(session_id, "assistant", "")  # content 稍后补全

    history = [
        {"role": m["role"], "content": m["content"]}
        for m in get_messages(session_id)
        if m["id"] != ai_msg_id  # 排除刚创建的空 assistant 占位
    ]
    # 用 LangGraph Agent 拿资料：检索 -> 评估够不够 -> 不够则改写重试
    knowledge_chunks = await run_retrieval_agent(tenant.tenant_id, body.content)

    async def event_stream():
        full = ""
        try:
            async for sse in stream_chat(
                session_messages=history,
                user_content=body.content,
                message_id=ai_msg_id,
                knowledge_chunks=knowledge_chunks,
            ):
                if '"type":"chunk"' in sse:
                    data = json.loads(sse.removeprefix("data: ").strip())
                    full += data["content"]
                yield sse
        except Exception as exc:
            yield _sse_event({"type": "error", "message": str(exc)})

        # 回填 AI 消息内容
        for m in session["messages"]:
            if m["id"] == ai_msg_id:
                m["content"] = full
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
