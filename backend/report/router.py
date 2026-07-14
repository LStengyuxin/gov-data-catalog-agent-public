from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from backend.dependencies import TenantContext, get_current_tenant
from backend.exceptions import ReportNotFoundError
from backend.report.service import build_report_docx, create_report_summary, get_report
from backend.schemas.generated import ReportSummaryRequest, ReportSummaryResponse

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

router = APIRouter(tags=["report"])


@router.post("/summarize", response_model=ReportSummaryResponse)
async def summarize(
    body: ReportSummaryRequest,
    tenant: TenantContext = Depends(get_current_tenant),
) -> ReportSummaryResponse:
    return await create_report_summary(tenant_id=tenant.tenant_id, body=body)


@router.get("/{report_id}/export")
async def export_report(
    report_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
) -> StreamingResponse:
    report = get_report(report_id, tenant.tenant_id)
    if report is None:
        raise ReportNotFoundError()

    stream = build_report_docx(report)
    return StreamingResponse(
        stream,
        media_type=DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{report_id}.docx"'},
    )
