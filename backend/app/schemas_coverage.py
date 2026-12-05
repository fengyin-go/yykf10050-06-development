"""条款覆盖核验接口的请求体契约。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RulePayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class EvidencePayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class AmendPayload(BaseModel):
    changes: dict[str, Any] = Field(default_factory=dict)


class ScreeningPayload(BaseModel):
    合同编号: str
    操作人: str = ""


class ReportPayload(BaseModel):
    合同编号: str
    筛查记录id: int | None = None
    创建人: str = ""


class FindingPayload(BaseModel):
    规则id: int
    证据ids: list[int]
    认定人: str
    附注: str = ""


class CorrectionPayload(BaseModel):
    规则id: int
    操作人: str


class ReportActionPayload(BaseModel):
    action: str
    操作人: str = ""
