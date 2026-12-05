"""条款覆盖核验领域服务。

业务规则：
- 模板按「责任主体 + 必备要件（解除权、可操作通知方式）」提出义务要求。
- 证据材料按归属主体隔离：只有同一责任主体的材料才能组成候选，甲方材料
  不能与乙方材料合办。
- 单一材料自带解除权与通知方式，或权利材料明确有效援引含通知方式的条款，
  才构成候选；联合证据必须保留两处原文、有效版本与引用关系。
- 机器筛查只输出「确实缺失 / 证据待认定 / 已经覆盖」三态；待认定不等于覆盖，
  只有确实缺失才允许审核报告签发补正。
- 报告归档后冻结当时的模板、原文与引用快照；条款换版或换模板只影响新筛查，
  旧报告始终按当时依据回查。
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from app.store import store

# ---- 三态判定 ----
MISSING = "确实缺失"
PENDING = "证据待认定"
COVERED = "已经覆盖"
VERDICTS = (MISSING, PENDING, COVERED)

# ---- 主体与模板要件 ----
PARTY_A = "甲方"
PARTY_B = "乙方"
RIGHT_ELEMENT = "解除权"
NOTICE_ELEMENT = "通知方式"
TEMPLATE_ELEMENTS = (RIGHT_ELEMENT, NOTICE_ELEMENT)

# ---- 账本名 ----
RULES_LEDGER = "coverage_rules"
EVIDENCE_LEDGER = "coverage_evidence"
SCREENING_LEDGER = "coverage_screenings"
REPORT_LEDGER = "coverage_reports"
FINDING_LEDGER = "coverage_findings"

# 报告状态
REPORT_DRAFT = "草稿"
REPORT_SUBMITTED = "待确认"
REPORT_ARCHIVED = "已归档"
REPORT_REOPENED = "已重开"
OPEN_REPORT_STATUSES = (REPORT_DRAFT, REPORT_SUBMITTED, REPORT_REOPENED)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def snapshot_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """冻结一份证据原文与版本，供认定记录和报告快照长期保存。"""
    keep = (
        "id", "合同编号", "材料名称", "归属主体", "条款来源", "条款编号",
        "条款原文", "有效版本", "当前有效", "权利内容", "含通知方式",
        "适用主体", "援引目标id", "援引条款",
    )
    return {key: deepcopy(evidence.get(key)) for key in keep}


def _resolve_target(
    evidence_rows: list[dict[str, Any]], target_id: Any
) -> dict[str, Any] | None:
    if target_id in (None, ""):
        return None
    return next((row for row in evidence_rows if row["id"] == target_id), None)


def evaluate_rule(
    rule: dict[str, Any], evidence_rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """纯函数：按模板要件与主体归属评估一条义务的覆盖判定。

    返回三态判定、候选联合证据（含两处原文与引用关系）以及待认定清单。
    本函数不读取任何已归档认定，机器侧永远不会自行给出「已经覆盖」。
    """
    contract = rule["合同编号"]
    subject = rule["责任主体"]
    contract_rows = [e for e in evidence_rows if e.get("合同编号") == contract]
    # 主体隔离：只有同一责任主体的材料才可组候选，甲方材料不得与乙方材料合办。
    own_rows = [
        e for e in contract_rows
        if e.get("当前有效") and e.get("归属主体") == subject
    ]
    excluded = [
        snapshot_evidence(e)
        for e in contract_rows
        if e.get("当前有效") and e.get("归属主体") != subject
    ]

    candidates: list[dict[str, Any]] = []
    pending_items: list[dict[str, Any]] = []
    right_rows = [e for e in own_rows if e.get("权利内容") == RIGHT_ELEMENT]

    for evidence in right_rows:
        # 单一材料同时具备解除权与可操作通知方式。
        if evidence.get("含通知方式"):
            candidates.append({
                "类型": "单一材料",
                "证据": [snapshot_evidence(evidence)],
                "引用关系": None,
            })
            continue
        target = _resolve_target(evidence_rows, evidence.get("援引目标id"))
        reference = {
            "权利材料id": evidence["id"],
            "援引条款": evidence.get("援引条款", ""),
            "目标材料id": evidence.get("援引目标id"),
        }
        if not evidence.get("援引目标id"):
            pending_items.append({
                "证据id": evidence["id"],
                "材料名称": evidence.get("材料名称"),
                "问题": "授予了解除权，但未写明可操作通知方式，也没有明确援引通知条款",
            })
            continue
        if target is None:
            pending_items.append({
                "证据id": evidence["id"],
                "材料名称": evidence.get("材料名称"),
                "问题": f"援引的{evidence.get('援引条款')}不存在，引用关系无法核验",
                **reference,
            })
            continue
        if not target.get("当前有效"):
            pending_items.append({
                "证据id": evidence["id"],
                "材料名称": evidence.get("材料名称"),
                "问题": f"援引的{target.get('材料名称')}已失效，引用不再有效",
                **reference,
            })
            continue
        if not target.get("含通知方式"):
            pending_items.append({
                "证据id": evidence["id"],
                "材料名称": evidence.get("材料名称"),
                "问题": f"援引的{target.get('材料名称')}不含可操作通知方式",
                **reference,
            })
            continue
        if subject not in (target.get("适用主体") or []):
            pending_items.append({
                "证据id": evidence["id"],
                "材料名称": evidence.get("材料名称"),
                "问题": f"援引的{target.get('材料名称')}通知方式不适用于{subject}",
                **reference,
            })
            continue
        # 同一主体 + 明确有效引用：联合候选成立，保留两处原文与版本。
        candidates.append({
            "类型": "联合证据",
            "证据": [snapshot_evidence(evidence), snapshot_evidence(target)],
            "引用关系": reference,
        })

    if not right_rows:
        verdict, reason = MISSING, f"未发现{subject}持有的解除权材料，模板要件无任何依据"
    elif candidates:
        joint = any(c["类型"] == "联合证据" for c in candidates)
        if joint:
            verdict, reason = PENDING, "联合依据候选成立，待法务完成联合认定后方可覆盖"
        else:
            verdict, reason = PENDING, "单一材料要件齐备，待法务登记认可后方可覆盖"
    else:
        verdict, reason = PENDING, "存在解除权材料但通知方式要件未闭合，证据待认定"

    return {
        "规则id": rule["id"],
        "模板名称": rule.get("模板名称"),
        "模板版本": rule.get("模板版本"),
        "责任主体": subject,
        "义务描述": rule.get("义务描述"),
        "必备要件": list(rule.get("必备要件", TEMPLATE_ELEMENTS)),
        "判定": verdict,
        "判定理由": reason,
        "候选": candidates,
        "待认定清单": pending_items,
        "排除的异主体材料": excluded,
    }


class CoverageService:
    """条款覆盖核验应用服务：登记、筛查、认定与报告签发闸门。"""

    # ---------- 模板要求项 ----------
    def list_rules(self, contract_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.ledger_rows(RULES_LEDGER)
        if contract_no:
            rows = [r for r in rows if r.get("合同编号") == contract_no]
        return rows

    def create_rule(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        required = ["合同编号", "模板名称", "责任主体", "义务描述"]
        missing = [f for f in required if not str(values.get(f) or "").strip()]
        if missing:
            return None, missing
        with store.ledger_edit(RULES_LEDGER) as rows:
            entry = {
                "id": _next_id(rows),
                "合同编号": values["合同编号"].strip(),
                "模板名称": values["模板名称"].strip(),
                "模板版本": str(values.get("模板版本") or "v1"),
                "责任主体": values["责任主体"].strip(),
                "义务描述": values["义务描述"].strip(),
                "必备要件": list(values.get("必备要件") or TEMPLATE_ELEMENTS),
                "状态": "启用",
                "创建时间": _now(),
            }
            rows.append(entry)
            return deepcopy(entry), []

    # ---------- 证据材料 ----------
    def list_evidence(self, contract_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.ledger_rows(EVIDENCE_LEDGER)
        if contract_no:
            rows = [r for r in rows if r.get("合同编号") == contract_no]
        return rows

    def register_evidence(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        required = ["合同编号", "材料名称", "归属主体", "条款来源", "条款编号", "条款原文"]
        missing = [f for f in required if not str(values.get(f) or "").strip()]
        if missing:
            return None, missing
        with store.ledger_edit(EVIDENCE_LEDGER) as rows:
            entry = {
                "id": _next_id(rows),
                "合同编号": values["合同编号"].strip(),
                "材料名称": values["材料名称"].strip(),
                "归属主体": values["归属主体"].strip(),
                "条款来源": values["条款来源"].strip(),
                "条款编号": values["条款编号"].strip(),
                "条款原文": values["条款原文"],
                "有效版本": 1,
                "当前有效": True,
                "权利内容": values.get("权利内容") or "",
                "含通知方式": bool(values.get("含通知方式")),
                "适用主体": list(values.get("适用主体") or [values["归属主体"].strip()]),
                "援引目标id": values.get("援引目标id"),
                "援引条款": values.get("援引条款") or "",
                "登记人": values.get("登记人") or "",
                "登记时间": _now(),
                "附注": values.get("附注") or "",
            }
            rows.append(entry)
            return deepcopy(entry), []

    def amend_evidence(
        self, evidence_id: int, changes: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """条款换版：旧版本留存并失效，新版本另起 id，引用关系按新版本重核。"""
        with store.ledger_edit(EVIDENCE_LEDGER) as rows:
            old = next((r for r in rows if r["id"] == evidence_id), None)
            if old is None:
                return None, f"证据材料 {evidence_id} 不存在"
            if not old.get("当前有效"):
                return None, f"材料 {old.get('材料名称')} 已失效，不能再次修订"
            old["当前有效"] = False
            new_row = deepcopy(old)
            new_row["id"] = _next_id(rows)
            new_row["有效版本"] = int(old.get("有效版本", 1)) + 1
            new_row["当前有效"] = True
            new_row["登记时间"] = _now()
            new_row["历史版本id"] = old["id"]
            # 默认保留援引，由被援引条款的有效性决定引用是否继续成立；
            # 若换版时显式清空援引，则按无明确引用处理。
            if changes.get("援引目标id") is not None:
                new_row["援引目标id"] = changes["援引目标id"]
                new_row["援引条款"] = changes.get("援引条款", "")
            for field in (
                "条款原文", "权利内容", "含通知方式", "适用主体",
                "援引条款", "附注", "材料名称",
            ):
                if field in changes and changes[field] is not None:
                    new_row[field] = changes[field]
            if "援引目标id" in changes and changes["援引目标id"] is None:
                new_row["援引条款"] = ""
            rows.append(new_row)
            return deepcopy(new_row), ""

    # ---------- 筛查 ----------
    def run_screening(self, contract_no: str, operator: str = "") -> dict[str, Any]:
        rules = [r for r in self.list_rules(contract_no) if r.get("状态") == "启用"]
        evidence_rows = store.ledger_rows(EVIDENCE_LEDGER)
        results = [evaluate_rule(rule, evidence_rows) for rule in rules]
        summary = {verdict: sum(1 for r in results if r["判定"] == verdict)
                   for verdict in VERDICTS}
        with store.ledger_edit(SCREENING_LEDGER) as rows:
            record = {
                "id": _next_id(rows),
                "合同编号": contract_no,
                "筛查时间": _now(),
                "操作人": operator,
                "判定汇总": summary,
                "规则判定": results,
            }
            rows.append(record)
            return deepcopy(record)

    def list_screenings(self, contract_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.ledger_rows(SCREENING_LEDGER)
        if contract_no:
            rows = [r for r in rows if r.get("合同编号") == contract_no]
        return rows

    def get_screening(self, screening_id: int) -> dict[str, Any] | None:
        return next(
            (r for r in store.ledger_rows(SCREENING_LEDGER) if r["id"] == screening_id),
            None,
        )

    # ---------- 审核报告 ----------
    def list_reports(self, contract_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.ledger_rows(REPORT_LEDGER)
        if contract_no:
            rows = [r for r in rows if r.get("合同编号") == contract_no]
        return rows

    def get_report(self, report_id: int) -> dict[str, Any] | None:
        return next(
            (r for r in store.ledger_rows(REPORT_LEDGER) if r["id"] == report_id),
            None,
        )

    def create_report(
        self, contract_no: str, screening_id: int | None = None, creator: str = ""
    ) -> tuple[dict[str, Any] | None, str]:
        if screening_id is None:
            screening = self.run_screening(contract_no, creator)
        else:
            screening = self.get_screening(screening_id)
            if screening is None or screening.get("合同编号") != contract_no:
                return None, "筛查记录不存在或不属于该合同"
        with store.ledger_edit(REPORT_LEDGER) as rows:
            seq = _next_id(rows)
            report = {
                "id": seq,
                "报告编号": f"COV-REPO-{seq:04d}",
                "合同编号": contract_no,
                "状态": REPORT_DRAFT,
                "筛查记录id": screening["id"],
                "模板快照": [
                    {
                        "规则id": item["规则id"],
                        "模板名称": item["模板名称"],
                        "模板版本": item["模板版本"],
                        "必备要件": item["必备要件"],
                        "义务描述": item["义务描述"],
                        "责任主体": item["责任主体"],
                    }
                    for item in screening["规则判定"]
                ],
                "筛查时间": screening["筛查时间"],
                "规则判定": deepcopy(screening["规则判定"]),
                "认定记录": [],
                "补正记录": [],
                "历史": [{"动作": "创建报告", "时间": _now(), "说明": creator}],
                "创建人": creator,
                "归档时间": None,
            }
            rows.append(report)
            return deepcopy(report), ""

    def _find_rule_entry(self, report: dict[str, Any], rule_id: int) -> dict[str, Any] | None:
        return next(
            (item for item in report["规则判定"] if item["规则id"] == rule_id), None
        )

    def adopt_finding(
        self,
        report_id: int,
        rule_id: int,
        evidence_ids: list[int],
        recognizer: str,
        remark: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """法务登记并认可一组依据；联合证据须两处原文与有效引用同时成立。"""
        rule = next(
            (r for r in store.ledger_rows(RULES_LEDGER) if r["id"] == rule_id), None
        )
        if rule is None:
            return None, f"模板要求项 {rule_id} 不存在"
        evidence_rows = store.ledger_rows(EVIDENCE_LEDGER)
        current = evaluate_rule(rule, evidence_rows)
        wanted = set(evidence_ids)
        matched = next(
            (c for c in current["候选"]
             if {e["id"] for e in c["证据"]} == wanted),
            None,
        )
        if matched is None:
            return None, (
                "所选材料不构成有效候选：须同一责任主体，且权利与通知方式要件闭合、"
                "援引关系明确有效"
            )
        with store.transaction() as db:
            reports = store.read_ledger(db, REPORT_LEDGER)
            report = next((r for r in reports if r["id"] == report_id), None)
            if report is None:
                return None, "审核报告不存在"
            if report["状态"] not in OPEN_REPORT_STATUSES:
                return None, "报告已归档，不能再补充认定；请重新打开或新建报告"
            entry = self._find_rule_entry(report, rule_id)
            if entry is None:
                return None, "该报告不含此模板义务"
            findings = store.read_ledger(db, FINDING_LEDGER)
            finding = {
                "id": _next_id(findings),
                "报告id": report_id,
                "规则id": rule_id,
                "认定类型": matched["类型"],
                "证据id": list(evidence_ids),
                "证据快照": deepcopy(matched["证据"]),
                "引用关系": deepcopy(matched["引用关系"]),
                "认定人": recognizer,
                "认定时间": _now(),
                "附注": remark,
                "状态": "有效",
            }
            findings.append(finding)
            report["认定记录"].append(deepcopy(finding))
            entry["判定"] = COVERED
            entry["判定理由"] = (
                f"法务已按{matched['类型']}认可，两处原文与有效版本已归档"
                if matched["类型"] == "联合证据"
                else "法务已登记认可单一材料，模板要件均有依据"
            )
            entry["adopted_finding_id"] = finding["id"]
            entry["候选"] = [deepcopy(matched)]
            report["历史"].append({
                "动作": "采纳依据", "时间": _now(),
                "说明": f"规则{rule_id} / {matched['类型']} / {recognizer}",
            })
            store.write_ledger(db, FINDING_LEDGER, findings)
            store.write_ledger(db, REPORT_LEDGER, reports)
            return deepcopy(finding), ""

    def issue_correction(
        self, report_id: int, rule_id: int, operator: str
    ) -> tuple[dict[str, Any] | None, str]:
        """报告签发接口：读取覆盖判定，只有确实缺失才签发补正。"""
        with store.ledger_edit(REPORT_LEDGER) as reports:
            report = next((r for r in reports if r["id"] == report_id), None)
            if report is None:
                return None, "审核报告不存在"
            if report["状态"] not in OPEN_REPORT_STATUSES:
                return None, "报告已归档，不能签发补正"
            entry = self._find_rule_entry(report, rule_id)
            if entry is None:
                return None, "该报告不含此模板义务"
            if entry["判定"] == COVERED:
                return None, "义务已有有效依据覆盖，不能就同一义务重复签发补正"
            if entry["判定"] == PENDING:
                return None, "存在证据待认定，须先完成核定，不能签发补正"
            record = {
                "规则id": rule_id,
                "义务描述": entry.get("义务描述"),
                "责任主体": entry.get("责任主体"),
                "签发时间": _now(),
                "签发人": operator,
                "补正要求": f"请补充{entry.get('责任主体')}的{RIGHT_ELEMENT}与可操作{NOTICE_ELEMENT}依据",
            }
            report["补正记录"].append(record)
            report["历史"].append({"动作": "签发补正", "时间": _now(), "说明": operator})
            return deepcopy(record), ""

    def run_report_action(
        self, report_id: int, action: str, operator: str
    ) -> tuple[dict[str, Any] | None, str]:
        with store.ledger_edit(REPORT_LEDGER) as reports:
            report = next((r for r in reports if r["id"] == report_id), None)
            if report is None:
                return None, "审核报告不存在"
            if action == "提交确认":
                if report["状态"] not in (REPORT_DRAFT, REPORT_REOPENED):
                    return None, "仅草稿或重开报告可提交确认"
                report["状态"] = REPORT_SUBMITTED
            elif action == "归档报告":
                if report["状态"] != REPORT_SUBMITTED:
                    return None, "仅待确认报告可归档"
                report["状态"] = REPORT_ARCHIVED
                report["归档时间"] = _now()
            elif action == "重新打开":
                if report["状态"] != REPORT_ARCHIVED:
                    return None, "仅已归档报告可重新打开"
                report["状态"] = REPORT_REOPENED
            else:
                return None, f"动作「{action}」不属于审核报告可执行范围"
            report["历史"].append({"动作": action, "时间": _now(), "说明": operator})
            return deepcopy(report), ""

    def list_findings(self, report_id: int | None = None) -> list[dict[str, Any]]:
        rows = store.ledger_rows(FINDING_LEDGER)
        if report_id is not None:
            rows = [r for r in rows if r.get("报告id") == report_id]
        return rows

    def pending_list(self, contract_no: str) -> list[dict[str, Any]]:
        """汇总当前所有待认定项，供法务重新打开报告后继续核定。"""
        evidence_rows = store.ledger_rows(EVIDENCE_LEDGER)
        items: list[dict[str, Any]] = []
        for rule in self.list_rules(contract_no):
            if rule.get("状态") != "启用":
                continue
            result = evaluate_rule(rule, evidence_rows)
            if result["判定"] == PENDING:
                items.append({
                    "规则id": rule["id"],
                    "义务描述": rule["义务描述"],
                    "责任主体": rule["责任主体"],
                    "判定理由": result["判定理由"],
                    "待认定清单": result["待认定清单"],
                    "候选": result["候选"],
                })
        return items


coverage_service = CoverageService()
