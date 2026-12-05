"""条款覆盖核验路由：模板要求项、证据材料、筛查、联合认定与报告签发闸门。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import ActionResult
from app.schemas_coverage import (
    AmendPayload,
    CorrectionPayload,
    EvidencePayload,
    FindingPayload,
    ReportActionPayload,
    ReportPayload,
    RulePayload,
    ScreeningPayload,
)
from app.services.coverage import coverage_service

router = APIRouter(prefix="/api/coverage", tags=["条款覆盖核验"])


def _ok(entry, message: str) -> ActionResult:
    return ActionResult(ok=True, message=message, entry=entry)


def _fail(missing_or_message, entry=None) -> ActionResult:
    if isinstance(missing_or_message, list):
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing_or_message)}")
    return ActionResult(ok=False, message=missing_or_message, entry=entry)


@router.get("/rules", response_model=dict)
def list_rules(合同编号: str | None = None) -> dict:
    return {"items": coverage_service.list_rules(合同编号)}


@router.post("/rules", response_model=ActionResult)
def create_rule(payload: RulePayload) -> ActionResult:
    entry, missing = coverage_service.create_rule(payload.values)
    return _fail(missing) if missing else _ok(entry, "模板要求项已登记")


@router.get("/evidence", response_model=dict)
def list_evidence(合同编号: str | None = None) -> dict:
    return {"items": coverage_service.list_evidence(合同编号)}


@router.post("/evidence", response_model=ActionResult)
def register_evidence(payload: EvidencePayload) -> ActionResult:
    entry, missing = coverage_service.register_evidence(payload.values)
    return _fail(missing) if missing else _ok(entry, "证据材料已登记")


@router.post("/evidence/{evidence_id}/amend", response_model=ActionResult)
def amend_evidence(evidence_id: int, payload: AmendPayload) -> ActionResult:
    entry, message = coverage_service.amend_evidence(evidence_id, payload.changes)
    if entry is None:
        return _fail(message)
    return _ok(entry, "条款已换版，旧版本留存失效，新版本待重新核验")


@router.post("/screenings", response_model=ActionResult)
def run_screening(payload: ScreeningPayload) -> ActionResult:
    record = coverage_service.run_screening(payload.合同编号, payload.操作人)
    return _ok(record, "覆盖筛查已完成")


@router.get("/screenings", response_model=dict)
def list_screenings(合同编号: str | None = None) -> dict:
    return {"items": coverage_service.list_screenings(合同编号)}


@router.get("/screenings/{screening_id}", response_model=dict)
def get_screening(screening_id: int) -> dict:
    record = coverage_service.get_screening(screening_id)
    if record is None:
        raise HTTPException(status_code=404, detail="筛查记录不存在")
    return record


@router.get("/pending", response_model=dict)
def pending_list(合同编号: str) -> dict:
    return {"合同编号": 合同编号, "items": coverage_service.pending_list(合同编号)}


@router.get("/reports", response_model=dict)
def list_reports(合同编号: str | None = None) -> dict:
    return {"items": coverage_service.list_reports(合同编号)}


@router.get("/reports/{report_id}", response_model=dict)
def get_report(report_id: int) -> dict:
    report = coverage_service.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="审核报告不存在")
    return report


@router.post("/reports", response_model=ActionResult)
def create_report(payload: ReportPayload) -> ActionResult:
    report, message = coverage_service.create_report(
        payload.合同编号, payload.筛查记录id, payload.创建人
    )
    return _fail(message) if message else _ok(report, "审核报告已生成并冻结筛查快照")


@router.post("/reports/{report_id}/findings", response_model=ActionResult)
def adopt_finding(report_id: int, payload: FindingPayload) -> ActionResult:
    finding, message = coverage_service.adopt_finding(
        report_id, payload.规则id, payload.证据ids, payload.认定人, payload.附注
    )
    return _fail(message) if message else _ok(finding, "联合依据已认定并归档，该义务按两处原文关闭")


@router.post("/reports/{report_id}/corrections", response_model=ActionResult)
def issue_correction(report_id: int, payload: CorrectionPayload) -> ActionResult:
    record, message = coverage_service.issue_correction(
        report_id, payload.规则id, payload.操作人
    )
    return _fail(message) if message else _ok(record, "补正要求已签发")


@router.post("/reports/{report_id}/actions", response_model=ActionResult)
def run_report_action(report_id: int, payload: ReportActionPayload) -> ActionResult:
    report, message = coverage_service.run_report_action(
        report_id, payload.action, payload.操作人
    )
    return _fail(message) if message else _ok(report, f"报告已{payload.action}")


@router.get("/findings", response_model=dict)
def list_findings(报告id: int | None = None) -> dict:
    return {"items": coverage_service.list_findings(报告id)}
