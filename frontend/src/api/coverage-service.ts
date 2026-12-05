import { request } from './client'

export type Verdict = '确实缺失' | '证据待认定' | '已经覆盖'

export type CoverageRule = {
  id: number
  合同编号: string
  模板名称: string
  模板版本: string
  责任主体: string
  义务描述: string
  必备要件: string[]
  状态: string
}

export type CoverageEvidence = {
  id: number
  合同编号: string
  材料名称: string
  归属主体: string
  条款来源: string
  条款编号: string
  条款原文: string
  有效版本: number
  当前有效: boolean
  权利内容: string
  含通知方式: boolean
  适用主体: string[]
  援引目标id: number | null
  援引条款: string
  历史版本id?: number
}

export type Candidate = {
  类型: string
  证据: CoverageEvidence[]
  引用关系: Record<string, unknown> | null
}

export type RuleVerdict = {
  规则id: number
  模板名称: string
  模板版本: string
  责任主体: string
  义务描述: string
  必备要件: string[]
  判定: Verdict
  判定理由: string
  候选: Candidate[]
  待认定清单: { 证据id: number; 材料名称: string; 问题: string }[]
  排除的异主体材料: CoverageEvidence[]
}

export type Screening = {
  id: number
  合同编号: string
  筛查时间: string
  判定汇总: Record<Verdict, number>
  规则判定: RuleVerdict[]
}

export type CoverageReport = {
  id: number
  报告编号: string
  合同编号: string
  状态: string
  筛查时间: string
  模板快照: Record<string, unknown>[]
  规则判定: RuleVerdict[]
  认定记录: Record<string, unknown>[]
  补正记录: Record<string, unknown>[]
  历史: { 动作: string; 时间: string; 说明: string }[]
  归档时间: string | null
}

type ActionResponse = { ok: boolean; message: string; entry?: Record<string, unknown> }

async function asJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  if (!response.ok) throw new Error(`接口返回 ${response.status}`)
  return (await response.json()) as T
}

export async function listRules(contractNo: string): Promise<CoverageRule[]> {
  const data = await asJson<{ items: CoverageRule[] }>(
    `/api/coverage/rules?合同编号=${encodeURIComponent(contractNo)}`,
  )
  return data.items
}

export async function createRule(values: Record<string, unknown>): Promise<ActionResponse> {
  return asJson('/api/coverage/rules', { method: 'POST', body: JSON.stringify({ values }) })
}

export async function listEvidence(contractNo: string): Promise<CoverageEvidence[]> {
  const data = await asJson<{ items: CoverageEvidence[] }>(
    `/api/coverage/evidence?合同编号=${encodeURIComponent(contractNo)}`,
  )
  return data.items
}

export async function registerEvidence(values: Record<string, unknown>): Promise<ActionResponse> {
  return asJson('/api/coverage/evidence', { method: 'POST', body: JSON.stringify({ values }) })
}

export async function amendEvidence(id: number, changes: Record<string, unknown>): Promise<ActionResponse> {
  return asJson(`/api/coverage/evidence/${id}/amend`, {
    method: 'POST',
    body: JSON.stringify({ changes }),
  })
}

export async function runScreening(contractNo: string, operator = ''): Promise<ActionResponse> {
  return asJson('/api/coverage/screenings', {
    method: 'POST',
    body: JSON.stringify({ 合同编号: contractNo, 操作人: operator }),
  })
}

export async function listScreenings(contractNo: string): Promise<Screening[]> {
  const data = await asJson<{ items: Screening[] }>(
    `/api/coverage/screenings?合同编号=${encodeURIComponent(contractNo)}`,
  )
  return data.items
}

export async function listReports(contractNo: string): Promise<CoverageReport[]> {
  const data = await asJson<{ items: CoverageReport[] }>(
    `/api/coverage/reports?合同编号=${encodeURIComponent(contractNo)}`,
  )
  return data.items
}

export async function getReport(id: number): Promise<CoverageReport> {
  return asJson(`/api/coverage/reports/${id}`)
}

export async function createReport(contractNo: string, screeningId: number | null): Promise<ActionResponse> {
  return asJson('/api/coverage/reports', {
    method: 'POST',
    body: JSON.stringify({ 合同编号: contractNo, 筛查记录id: screeningId, 创建人: '法务' }),
  })
}

export async function adoptFinding(
  reportId: number,
  ruleId: number,
  evidenceIds: number[],
  recognizer: string,
): Promise<ActionResponse> {
  return asJson(`/api/coverage/reports/${reportId}/findings`, {
    method: 'POST',
    body: JSON.stringify({ 规则id: ruleId, 证据ids: evidenceIds, 认定人: recognizer }),
  })
}

export async function issueCorrection(reportId: number, ruleId: number): Promise<ActionResponse> {
  return asJson(`/api/coverage/reports/${reportId}/corrections`, {
    method: 'POST',
    body: JSON.stringify({ 规则id: ruleId, 操作人: '法务' }),
  })
}

export async function runReportAction(
  reportId: number,
  action: '提交确认' | '归档报告' | '重新打开',
): Promise<ActionResponse> {
  return asJson(`/api/coverage/reports/${reportId}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, 操作人: '法务' }),
  })
}
