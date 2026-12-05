<template>
  <section class="page coverage-page">
    <header class="page-head">
      <div>
        <h2>条款覆盖核验</h2>
        <p class="page-desc">
          按模板要件核验缺失条款：同一责任主体的解除权与可操作通知方式齐备方可覆盖，
          联合证据须明确有效援引；待认定不能签发补正，只有确实缺失才可补正。
        </p>
      </div>
      <div class="page-actions">
        <label class="contract-picker">
          <span>合同编号</span>
          <input v-model="contractNo" data-testid="contract-input" placeholder="如 CONT-JOINT-01" />
        </label>
        <button class="btn primary" data-testid="load-contract" type="button" @click="reload">
          加载合同
        </button>
      </div>
    </header>

    <template v-if="loaded">
      <div class="stat-row">
        <article class="stat-card verdict-missing">
          <span class="stat-label">确实缺失</span>
          <strong class="stat-value">{{ countOf('确实缺失') }}</strong>
        </article>
        <article class="stat-card verdict-pending">
          <span class="stat-label">证据待认定</span>
          <strong class="stat-value">{{ countOf('证据待认定') }}</strong>
        </article>
        <article class="stat-card verdict-covered">
          <span class="stat-label">已经覆盖</span>
          <strong class="stat-value">{{ countOf('已经覆盖') }}</strong>
        </article>
      </div>

      <div class="coverage-grid">
        <!-- 模板要求项 -->
        <section class="panel">
          <h3>模板要求项（主体 / 解除权 / 通知方式）</h3>
          <form class="inline-form" @submit.prevent="addRule">
            <input v-model="ruleForm.模板名称" placeholder="模板名称" required />
            <select v-model="ruleForm.责任主体" required>
              <option value="乙方">乙方</option>
              <option value="甲方">甲方</option>
            </select>
            <input v-model="ruleForm.义务描述" placeholder="义务描述" required />
            <button class="btn" type="submit">登记要求项</button>
          </form>
          <ul class="plain-list">
            <li v-for="rule in rules" :key="rule.id">
              <strong>#{{ rule.id }} {{ rule.模板名称 }}（{{ rule.模板版本 }}）</strong>
              <span class="muted">责任主体：{{ rule.责任主体 }}</span>
              <span class="muted">要件：{{ rule.必备要件.join('、') }}</span>
              <span>{{ rule.义务描述 }}</span>
            </li>
            <li v-if="!rules.length" class="empty-state">暂无模板要求项</li>
          </ul>
        </section>

        <!-- 证据材料 -->
        <section class="panel">
          <h3>证据材料登记（按主体隔离，保留原文与版本）</h3>
          <form class="evidence-form" @submit.prevent="addEvidence">
            <input v-model="evidenceForm.材料名称" placeholder="材料名称" required />
            <select v-model="evidenceForm.归属主体" required>
              <option value="乙方">乙方</option>
              <option value="甲方">甲方</option>
            </select>
            <input v-model="evidenceForm.条款来源" placeholder="条款来源（正文/附件）" required />
            <input v-model="evidenceForm.条款编号" placeholder="条款编号" required />
            <textarea v-model="evidenceForm.条款原文" placeholder="条款原文" rows="2" required></textarea>
            <label class="check-line">
              <input v-model="evidenceForm.权利解除" type="checkbox" /> 授予解除权
            </label>
            <label class="check-line">
              <input v-model="evidenceForm.含通知方式" type="checkbox" /> 自带可操作通知方式
            </label>
            <select v-model="evidenceForm.援引目标id">
              <option :value="null">不援引其他条款</option>
              <option v-for="e in evidence" :key="e.id" :value="e.id">
                援引 #{{ e.id }} {{ e.材料名称 }}（{{ e.条款编号 }}）
              </option>
            </select>
            <input v-model="evidenceForm.援引条款" placeholder="援引条款写法（如 正文第八条）" />
            <button class="btn" type="submit">登记证据</button>
          </form>

          <ul class="evidence-list">
            <li v-for="e in evidence" :key="e.id" :class="{ invalid: !e.当前有效 }">
              <header>
                <strong>#{{ e.id }} {{ e.材料名称 }}</strong>
                <span class="tag" :class="e.归属主体 === '乙方' ? 'tag-b' : 'tag-a'">{{ e.归属主体 }}</span>
                <span class="tag">v{{ e.有效版本 }}{{ e.当前有效 ? '' : '·已失效' }}</span>
              </header>
              <p class="clause-text">{{ e.条款原文 }}</p>
              <p class="muted">
                {{ e.权利内容 ? '含解除权' : '无解除权' }} ｜
                {{ e.含通知方式 ? '含通知方式' : '无通知方式' }} ｜
                适用：{{ e.适用主体.join('、') || '—' }} ｜
                援引：{{ e.援引条款 || '无' }}
              </p>
              <button
                v-if="e.当前有效"
                class="link"
                type="button"
                @click="limitToPartyA(e.id)"
              >
                换版：通知方式改为只适用甲方
              </button>
            </li>
            <li v-if="!evidence.length" class="empty-state">暂无证据材料</li>
          </ul>
        </section>
      </div>

      <!-- 筛查与报告 -->
      <section class="panel">
        <div class="panel-head">
          <h3>覆盖筛查与审核报告</h3>
          <div class="page-actions">
            <button class="btn primary" data-testid="run-screening" type="button" @click="screen">
              新增筛查
            </button>
            <button class="btn" type="button" :disabled="!lastScreening" @click="openReport">
              生成审核报告
            </button>
          </div>
        </div>

        <div v-if="message" class="notice" :class="messageOk ? 'notice-ok' : 'notice-err'">
          {{ message }}
        </div>

        <div v-if="lastScreening" class="screening-summary">
          <span class="muted">最近筛查 #{{ lastScreening.id }} · {{ lastScreening.筛查时间 }}</span>
        </div>

        <div class="table-scroll">
          <table class="data-table verdict-table">
            <thead>
              <tr>
                <th>规则</th>
                <th>责任主体</th>
                <th>判定</th>
                <th>判定理由 / 待认定清单</th>
                <th>候选联合依据</th>
                <th>报告操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in activeVerdicts" :key="item.规则id" :data-verdict="item.判定">
                <td>{{ item.模板名称 }}<br /><span class="muted">{{ item.义务描述 }}</span></td>
                <td>{{ item.责任主体 }}</td>
                <td><span class="verdict-badge" :class="verdictClass(item.判定)">{{ item.判定 }}</span></td>
                <td>
                  <p>{{ item.判定理由 }}</p>
                  <ul v-if="item.待认定清单.length" class="pending-list">
                    <li v-for="p in item.待认定清单" :key="p.证据id">
                      #{{ p.证据id }} {{ p.材料名称 }}：{{ p.问题 }}
                    </li>
                  </ul>
                </td>
                <td>
                  <div v-for="c in item.候选" :key="c.类型" class="candidate-box">
                    <strong>{{ c.类型 }}</strong>
                    <span v-for="ev in c.证据" :key="ev.id" class="candidate-evidence">
                      #{{ ev.id }} {{ ev.材料名称 }} v{{ ev.有效版本 }}
                    </span>
                    <span v-if="c.引用关系" class="muted">
                      引用：{{ c.引用关系.援引条款 }}
                    </span>
                  </div>
                  <span v-if="!item.候选.length" class="muted">无候选</span>
                </td>
                <td class="row-actions" v-if="activeReport">
                  <button
                    class="link"
                    type="button"
                    :disabled="item.判定 !== '确实缺失'"
                    @click="correct(item.规则id)"
                  >
                    签发补正
                  </button>
                  <button
                    v-for="c in item.候选"
                    :key="c.类型"
                    class="link"
                    type="button"
                    :disabled="item.判定 === '已经覆盖' || activeReport.状态 === '已归档'"
                    @click="recognize(item.规则id, c.证据.map((ev) => ev.id))"
                  >
                    认定{{ c.类型 }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 报告档案与版本回查 -->
      <section v-if="reports.length" class="panel">
        <h3>审核报告档案（归档后冻结旧模板与旧原文）</h3>
        <ul class="report-list">
          <li v-for="report in reports" :key="report.id" :class="{ archived: report.状态 === '已归档' }">
            <header>
              <strong>{{ report.报告编号 }}</strong>
              <span class="tag">状态：{{ report.状态 }}</span>
              <span class="muted">筛查于 {{ report.筛查时间 }}</span>
              <span v-if="report.归档时间" class="muted">归档于 {{ report.归档时间 }}</span>
            </header>
            <div class="report-verdicts">
              <span v-for="v in report.规则判定" :key="v.规则id" class="report-verdict">
                {{ v.模板名称 }}：
                <span class="verdict-badge" :class="verdictClass(v.判定)">{{ v.判定 }}</span>
              </span>
            </div>
            <p class="muted">补正 {{ report.补正记录.length }} 份 ｜ 认定 {{ report.认定记录.length }} 组</p>
            <div class="row-actions">
              <button
                v-if="report.状态 === '草稿' || report.状态 === '已重开'"
                class="link" type="button" @click="reportAction(report.id, '提交确认')"
              >提交确认</button>
              <button
                v-if="report.状态 === '待确认'"
                class="link" type="button" @click="reportAction(report.id, '归档报告')"
              >归档报告</button>
              <button
                v-if="report.状态 === '已归档'"
                class="link" type="button" @click="reportAction(report.id, '重新打开')"
              >重新打开</button>
              <button class="link" type="button" @click="inspect(report.id)">查看快照原文</button>
            </div>
          </li>
        </ul>
      </section>
    </template>

    <footer class="page-foot">
      <span v-if="message" class="error-text">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

import {
  adoptFinding,
  amendEvidence,
  createReport,
  createRule,
  getReport,
  issueCorrection,
  listEvidence,
  listReports,
  listRules,
  listScreenings,
  registerEvidence,
  runReportAction,
  runScreening,
  type CoverageEvidence,
  type CoverageReport,
  type CoverageRule,
  type RuleVerdict,
  type Screening,
} from '@/api/coverage-service'

const contractNo = ref('CONT-JOINT-01')
const loaded = ref(false)
const message = ref('')
const messageOk = ref(true)

const rules = ref<CoverageRule[]>([])
const evidence = ref<CoverageEvidence[]>([])
const screenings = ref<Screening[]>([])
const reports = ref<CoverageReport[]>([])
const activeReport = ref<CoverageReport | null>(null)

const ruleForm = ref({ 模板名称: '解除权与通知方式模板', 责任主体: '乙方', 义务描述: '乙方应享有解除权并具备可操作通知方式' })
const evidenceForm = ref({
  材料名称: '', 归属主体: '乙方', 条款来源: '', 条款编号: '', 条款原文: '',
  权利解除: true, 含通知方式: false, 援引目标id: null as number | null, 援引条款: '',
})

const lastScreening = computed(() => screenings.value.at(-1) ?? null)
const activeVerdicts = computed<RuleVerdict[]>(() => {
  if (activeReport.value) return activeReport.value.规则判定
  return lastScreening.value?.规则判定 ?? []
})

function notify(text: string, ok = true) {
  message.value = text
  messageOk.value = ok
}

function countOf(verdict: string): number {
  return activeVerdicts.value.filter((item) => item.判定 === verdict).length
}

function verdictClass(verdict: string): string {
  if (verdict === '确实缺失') return 'verdict-missing'
  if (verdict === '证据待认定') return 'verdict-pending'
  return 'verdict-covered'
}

async function reload() {
  if (!contractNo.value.trim()) {
    notify('请先填写合同编号', false)
    return
  }
  loaded.value = true
  const no = contractNo.value.trim()
  const [ruleRows, evidenceRows, screeningRows, reportRows] = await Promise.all([
    listRules(no), listEvidence(no), listScreenings(no), listReports(no),
  ])
  rules.value = ruleRows
  evidence.value = evidenceRows
  screenings.value = screeningRows
  reports.value = reportRows
  const latest = reportRows.at(-1)
  activeReport.value = latest ? await getReport(latest.id) : null
}

async function addRule() {
  const result = await createRule({
    合同编号: contractNo.value,
    模板名称: ruleForm.value.模板名称,
    责任主体: ruleForm.value.责任主体,
    义务描述: ruleForm.value.义务描述,
  })
  notify(result.message, result.ok)
  if (result.ok) await reload()
}

async function addEvidence() {
  const result = await registerEvidence({
    合同编号: contractNo.value,
    材料名称: evidenceForm.value.材料名称,
    归属主体: evidenceForm.value.归属主体,
    条款来源: evidenceForm.value.条款来源,
    条款编号: evidenceForm.value.条款编号,
    条款原文: evidenceForm.value.条款原文,
    权利内容: evidenceForm.value.权利解除 ? '解除权' : '',
    含通知方式: evidenceForm.value.含通知方式,
    适用主体: [evidenceForm.value.归属主体],
    援引目标id: evidenceForm.value.援引目标id,
    援引条款: evidenceForm.value.援引条款,
  })
  notify(result.message, result.ok)
  if (result.ok) await reload()
}

async function limitToPartyA(evidenceId: number) {
  const result = await amendEvidence(evidenceId, { 适用主体: ['甲方'] })
  notify(result.message, result.ok)
  if (result.ok) await reload()
}

async function screen() {
  const result = await runScreening(contractNo.value)
  notify(result.message, result.ok)
  await reload()
}

async function openReport() {
  const result = await createReport(contractNo.value, lastScreening.value?.id ?? null)
  notify(result.message, result.ok)
  if (result.ok) await reload()
}

async function correct(ruleId: number) {
  if (!activeReport.value) return
  const result = await issueCorrection(activeReport.value.id, ruleId)
  notify(result.message, result.ok)
  if (result.ok) activeReport.value = await getReport(activeReport.value.id)
}

async function recognize(ruleId: number, evidenceIds: number[]) {
  if (!activeReport.value) return
  const result = await adoptFinding(activeReport.value.id, ruleId, evidenceIds, '法务')
  notify(result.message, result.ok)
  if (result.ok) {
    activeReport.value = await getReport(activeReport.value.id)
    await reload()
  }
}

async function reportAction(reportId: number, action: '提交确认' | '归档报告' | '重新打开') {
  const result = await runReportAction(reportId, action)
  notify(result.message, result.ok)
  if (result.ok) await reload()
}

async function inspect(reportId: number) {
  const report = await getReport(reportId)
  const findings = report.认定记录
    .map((f) => {
      const rows = (f.证据快照 as CoverageEvidence[]).map(
        (e) => `  · #${e.id} ${e.材料名称} v${e.有效版本}\n    ${e.条款原文}`,
      )
      return `认定类型：${f.认定类型}\n${rows.join('\n')}`
    })
    .join('\n\n')
  notify(findings ? `快照原文回查：\n${findings}` : '该报告暂无认定快照', true)
}
</script>

<style scoped>
.coverage-grid {
  display: grid;
  grid-template-columns: minmax(320px, 1fr) minmax(380px, 1.4fr);
  gap: 16px;
}
.panel {
  background: #fff;
  border: 1px solid #e3e6ee;
  border-radius: 10px;
  padding: 16px;
  margin-bottom: 16px;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.inline-form,
.evidence-form {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.inline-form input,
.inline-form select,
.evidence-form input,
.evidence-form select,
.evidence-form textarea {
  flex: 1 1 140px;
  padding: 6px 8px;
  border: 1px solid #cfd5e2;
  border-radius: 6px;
}
.evidence-form textarea {
  flex-basis: 100%;
}
.check-line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.plain-list,
.evidence-list,
.report-list,
.pending-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.plain-list li,
.evidence-list li,
.report-list li {
  border: 1px solid #edf0f6;
  border-radius: 8px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.evidence-list li.invalid {
  opacity: 0.55;
  background: #f7f8fa;
}
.evidence-list header,
.report-list header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.clause-text {
  margin: 4px 0;
  white-space: pre-wrap;
  color: #2b2f3a;
}
.muted {
  color: #7a8194;
  font-size: 13px;
}
.tag {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #eef1f7;
}
.tag-a { background: #fdecec; color: #b4433a; }
.tag-b { background: #e8f3ff; color: #245bbd; }
.verdict-badge {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 13px;
  white-space: nowrap;
}
.verdict-missing { background: #fdecec; color: #b4433a; }
.verdict-pending { background: #fff5e0; color: #ad6a12; }
.verdict-covered { background: #e7f6ec; color: #247440; }
.stat-card.verdict-missing { border-left: 4px solid #d9534f; }
.stat-card.verdict-pending { border-left: 4px solid #e6a23c; }
.stat-card.verdict-covered { border-left: 4px solid #48a868; }
.candidate-box {
  display: flex;
  flex-direction: column;
  gap: 2px;
  border: 1px dashed #c8d0e0;
  border-radius: 6px;
  padding: 6px 8px;
  margin-bottom: 6px;
}
.candidate-evidence {
  font-size: 13px;
}
.pending-list li {
  border: none;
  padding: 2px 0;
  color: #ad6a12;
}
.report-list li.archived {
  background: #f8faf7;
  border-color: #d8ead9;
}
.report-verdicts {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.notice {
  border-radius: 8px;
  padding: 10px 12px;
  margin: 10px 0;
  white-space: pre-wrap;
}
.notice-ok { background: #e7f6ec; color: #247440; }
.notice-err { background: #fdecec; color: #b4433a; }
.contract-picker {
  display: flex;
  align-items: center;
  gap: 8px;
}
.contract-picker input {
  padding: 6px 8px;
  border: 1px solid #cfd5e2;
  border-radius: 6px;
}
@media (max-width: 980px) {
  .coverage-grid { grid-template-columns: 1fr; }
}
</style>
