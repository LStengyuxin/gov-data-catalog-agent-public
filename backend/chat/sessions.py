from __future__ import annotations

import uuid
from datetime import datetime, timezone

# session_id → { tenant_id, customer_id, messages, created_at }
SESSIONS: dict[str, dict] = {}


def create_session(tenant_id: str, customer_id: str) -> dict:
    sid = f"sess_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    SESSIONS[sid] = {
        "tenant_id": tenant_id,
        "customer_id": customer_id,
        "messages": [],
        "created_at": now,
    }
    return {"session_id": sid, "customer_id": customer_id, "created_at": now}


def get_session(session_id: str, tenant_id: str) -> dict | None:
    s = SESSIONS.get(session_id)
    if s is None or s["tenant_id"] != tenant_id:
        return None
    return s


def add_message(session_id: str, role: str, content: str) -> str:
    msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    SESSIONS[session_id]["messages"].append({
        "id": msg_id,
        "role": role,
        "content": content,
        "created_at": datetime.now(timezone.utc),
    })
    return msg_id


def get_messages(session_id: str) -> list[dict]:
    return SESSIONS[session_id]["messages"]
