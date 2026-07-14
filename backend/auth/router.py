from __future__ import annotations

from fastapi import APIRouter

from backend.auth.utils import create_access_token
from backend.chat.store import get_user, is_tenant_active, verify_password
from backend.exceptions import InvalidCredentialsError, TenantDisabledError
from backend.schemas.generated import LoginRequest, LoginResponse

router = APIRouter(tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest) -> LoginResponse:
    user = get_user(body.username)
    if user is None or not verify_password(
        body.password.get_secret_value(), user["password_hash"]
    ):
        raise InvalidCredentialsError()

    tenant_id: str = user["tenant_id"]
    if not is_tenant_active(tenant_id):
        raise TenantDisabledError()

    token = create_access_token(user_id=body.username, tenant_id=tenant_id)
    return LoginResponse(access_token=token, token_type="bearer", expires_in=86400)
