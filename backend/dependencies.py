from __future__ import annotations

from pydantic import BaseModel
from fastapi import Header

from backend.auth.utils import decode_token
from backend.chat.store import is_tenant_active
from backend.exceptions import TenantDisabledError, UnauthorizedError


class TenantContext(BaseModel):
    tenant_id: str
    user_id: str


async def get_current_tenant(
    authorization: str | None = Header(default=None, description="Bearer <jwt_token>"),
) -> TenantContext:
    if not authorization:
        raise UnauthorizedError("缺少 Authorization Header")
    if not authorization.startswith("Bearer "):
        raise UnauthorizedError("Authorization Header 格式必须为 Bearer <token>")

    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise UnauthorizedError("Token 不能为空")

    payload = decode_token(token)

    user_id: str | None = payload.get("sub")
    tenant_id: str | None = payload.get("tid")

    if not user_id or not tenant_id:
        raise UnauthorizedError("Token 中缺少用户或租户信息")

    if not is_tenant_active(tenant_id):
        raise TenantDisabledError()

    return TenantContext(tenant_id=tenant_id, user_id=user_id)
