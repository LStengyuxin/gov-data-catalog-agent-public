from __future__ import annotations

import bcrypt


def _hash(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


# ── 预置租户 ───────────────────────────────────────────────
TENANTS: dict[str, dict] = {
    "tenant_01": {"name": "测试租户", "active": True},
    "tenant_disabled": {"name": "已禁用租户", "active": False},
}

# ── 预置用户 (密码明文: admin123) ──────────────────────────
USERS: dict[str, dict] = {
    "admin@example.com": {
        "password_hash": _hash("admin123"),
        "tenant_id": "tenant_01",
    },
    "disabled@example.com": {
        "password_hash": _hash("admin123"),
        "tenant_id": "tenant_disabled",
    },
}

# ── 聊天记录（生产环境应迁移至 PostgreSQL）─────────────────
CHAT_MESSAGES: list[dict] = []


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def get_user(username: str) -> dict | None:
    return USERS.get(username)


def is_tenant_active(tenant_id: str) -> bool:
    tenant = TENANTS.get(tenant_id)
    return tenant is not None and tenant["active"]


def get_chat_history(
    tenant_id: str, customer_id: str, page: int, page_size: int
) -> tuple[list[dict], int]:
    filtered = [
        m
        for m in CHAT_MESSAGES
        if m["tenant_id"] == tenant_id and m["customer_id"] == customer_id
    ]
    total = len(filtered)
    start = (page - 1) * page_size
    return filtered[start : start + page_size], total
