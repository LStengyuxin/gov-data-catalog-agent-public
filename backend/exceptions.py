from __future__ import annotations

from fastapi import HTTPException


class AppError(HTTPException):
    """所有业务异常的基类，响应体统一为 { "error": { "code": ..., "message": ... } }."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(
            status_code=status_code,
            detail={"error": {"code": code, "message": message}},
        )


class UnauthorizedError(AppError):
    def __init__(self, message: str = "认证失败，请重新登录") -> None:
        super().__init__(status_code=401, code="UNAUTHORIZED", message=message)


class InvalidCredentialsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="用户名或密码错误",
        )


class TenantDisabledError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=403,
            code="TENANT_DISABLED",
            message="租户已被禁用，请联系管理员",
        )


class SessionNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message="会话不存在",
        )


class ReportNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=404,
            code="REPORT_NOT_FOUND",
            message="报告尚未生成或不存在",
        )


class KnowledgeTaskNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=404,
            code="KNOWLEDGE_TASK_NOT_FOUND",
            message="知识库任务不存在",
        )
