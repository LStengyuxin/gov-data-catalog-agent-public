from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, UploadFile

from backend.dependencies import TenantContext, get_current_tenant
from backend.exceptions import KnowledgeTaskNotFoundError
from backend.knowledge.service import create_upload_task, get_task, process_upload_task
from backend.schemas.generated import KnowledgeTaskStatusResponse, KnowledgeUploadResponse

router = APIRouter(tags=["knowledge"])


@router.post("/upload", response_model=KnowledgeUploadResponse, status_code=202)
async def upload_knowledge(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    tenant: TenantContext = Depends(get_current_tenant),
) -> KnowledgeUploadResponse:
    content = await file.read()
    task = create_upload_task(
        tenant_id=tenant.tenant_id,
        filename=file.filename or "upload.bin",
        content=content,
    )
    background_tasks.add_task(process_upload_task, task["task_id"], content)
    return KnowledgeUploadResponse(task_id=task["task_id"], status=task["status"])


@router.get("/tasks/{task_id}", response_model=KnowledgeTaskStatusResponse)
async def task_status(
    task_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
) -> KnowledgeTaskStatusResponse:
    task = get_task(task_id, tenant.tenant_id)
    if task is None:
        raise KnowledgeTaskNotFoundError()
    return KnowledgeTaskStatusResponse(
        task_id=task["task_id"],
        status=task["status"],
        chunk_count=task["chunk_count"],
        error=task["error"] or "",
    )
