# 条款覆盖核验领域测试：三态判定、联合证据、报告签发闸门与版本快照。
from __future__ import annotations

import importlib
import sys

import pytest

from app.services import coverage as coverage_module
from app.services.coverage import (
    COVERED,
    MISSING,
    PENDING,
    CoverageService,
    coverage_service,
)

CONTRACT = "CONT-JOINT-01"
RULE_TEMPLATE = "解除权与通知方式模板"
PARTY_B = "乙方"
PARTY_A = "甲方"


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    """每个测试使用独立 sqlite 文件，并重建单例 store 与领域服务。"""
    db_path = tmp_path / "coverage.sqlite3"
    monkeypatch.setenv("WORKBENCH_DB", str(db_path))
    for name in list(sys.modules):
        if name == "app.store" or name.startswith("app.store."):
            del sys.modules[name]
    store_module = importlib.import_module("app.store")
    monkeypatch.setattr(coverage_module, "store", store_module.store)
    service = CoverageService()
    return service, store_module.store


def make_rule(service: CoverageService) -> int:
    entry, missing = service.create_rule({
        "合同编号": CONTRACT,
        "模板名称": RULE_TEMPLATE,
        "模板版本": "v1",
        "责任主体": PARTY_B,
        "义务描述": "乙方应享有解除权并具备可操作的通知方式",
    })
    assert not missing
    return entry["id"]


def verdict_for(screening: dict, rule_id: int) -> dict:
    return next(item for item in screening["规则判定"] if item["规则id"] == rule_id)


def party_a_notice(service: CoverageService) -> int:
    entry, missing = service.register_evidence({
        "合同编号": CONTRACT,
        "材料名称": "正文第八条",
        "归属主体": PARTY_A,
        "条款来源": "合同正文",
        "条款编号": "第八条",
        "条款原文": "甲方解除合同的，应以书面形式通知对方，通知自送达之日生效。",
        "权利内容": "解除权",
        "含通知方式": True,
        "适用主体": [PARTY_A, PARTY_B],
    })
    assert not missing
    return entry["id"]


def party_b_attachment(service: CoverageService, target_id=None, ref_text="") -> int:
    entry, missing = service.register_evidence({
        "合同编号": CONTRACT,
        "材料名称": "乙方解除权附件",
        "归属主体": PARTY_B,
        "条款来源": "签署附件",
        "条款编号": "附件二·第1款",
        "条款原文": "乙方在对方根本违约时有权解除本合同。",
        "权利内容": "解除权",
        "含通知方式": False,
        "适用主体": [PARTY_B],
        "援引目标id": target_id,
        "援引条款": ref_text,
        "登记人": "法务",
    })
    assert not missing
    return entry["id"]


@pytest.fixture()
def archived_joint_report(isolated_db):
    """构造一份已归档、且乙方义务经联合证据认定为已覆盖的报告。"""
    service, _store = isolated_db
    rule_id = make_rule(service)
    notice_id = party_a_notice(service)
    attachment_id = party_b_attachment(
        service, target_id=notice_id, ref_text="正文第八条"
    )
    screening = service.run_screening(CONTRACT)
    report, _ = service.create_report(CONTRACT, screening["id"])
    # 未认定前不能误发补正。
    _record, msg = service.issue_correction(report["id"], rule_id, "法务")
    assert "待认定" in msg
    finding, msg = service.adopt_finding(
        report["id"], rule_id, [attachment_id, notice_id], "法务"
    )
    assert not msg and finding["认定类型"] == "联合证据"
    service.run_report_action(report["id"], "提交确认", "法务")
    archived, msg = service.run_report_action(report["id"], "归档报告", "法务")
    assert not msg
    return service, rule_id, notice_id, attachment_id, archived


class TestThreePhaseScreening:
    def test_phase1_only_party_a_clause_is_missing(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        notice_id = party_a_notice(service)

        screening = service.run_screening(CONTRACT, "法务")
        item = verdict_for(screening, rule_id)
        # 只提供甲方解除权正文，核对乙方义务确实缺失。
        assert item["判定"] == MISSING
        # 甲方材料仍可回查，但作为异主体材料被排除，不能与乙方材料合办。
        assert item["排除的异主体材料"][0]["id"] == notice_id
        assert service.list_evidence(CONTRACT)[0]["条款原文"].startswith("甲方")

        report, msg = service.create_report(CONTRACT, screening["id"], "法务")
        assert not msg
        record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert not msg
        assert record["责任主体"] == PARTY_B

    def test_phase2_attachment_without_reference_stays_pending(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        party_a_notice(service)
        # 对乙方有效但未写清通知方式，也没有明确引用。
        attachment_id = party_b_attachment(service)

        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        assert item["判定"] == PENDING
        assert item["待认定清单"][0]["证据id"] == attachment_id
        assert "没有明确援引" in item["待认定清单"][0]["问题"]

        report, _ = service.create_report(CONTRACT, screening["id"])
        # 待认定不能算已覆盖，也不能签发补正。
        _record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert "待认定" in msg
        # 也不能把它当作已覆盖直接登记。
        _finding, msg = service.adopt_finding(
            report["id"], rule_id, [attachment_id], "法务"
        )
        assert "不构成有效候选" in msg

    def test_phase3_joint_evidence_requires_recognition_then_closes(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        notice_id = party_a_notice(service)
        # 法务登记并认可明确援引第八条的乙方附件。
        attachment_id = party_b_attachment(
            service, target_id=notice_id, ref_text="正文第八条"
        )

        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        # 无人另行认定整组证据前，机器只给待认定。
        assert item["判定"] == PENDING
        candidate = item["候选"][0]
        assert candidate["类型"] == "联合证据"
        assert {e["id"] for e in candidate["证据"]} == {notice_id, attachment_id}
        assert candidate["引用关系"]["援引条款"] == "正文第八条"

        report, _ = service.create_report(CONTRACT, screening["id"])
        # 情形一：未做联合认定即提交报告，仍不能误发补正。
        _record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert "待认定" in msg

        # 情形二：法务完成联合认定，义务按两处原文关闭。
        finding, msg = service.adopt_finding(
            report["id"], rule_id, [attachment_id, notice_id], "法务"
        )
        assert not msg
        assert finding["认定类型"] == "联合证据"
        assert len(finding["证据快照"]) == 2
        assert finding["引用关系"]["目标材料id"] == notice_id

        report = service.get_report(report["id"])
        assert verdict_for(report, rule_id)["判定"] == COVERED
        # 已覆盖后不能继续发同一义务的补正。
        _record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert "覆盖" in msg

        # 归档报告。
        report, msg = service.run_report_action(report["id"], "提交确认", "法务")
        assert not msg
        report, msg = service.run_report_action(report["id"], "归档报告", "法务")
        assert not msg
        assert report["状态"] == "已归档"
        assert report["归档时间"]

    def test_phase4_amendment_invalidates_new_screening_but_old_report_kept(
        self, archived_joint_report
    ):
        service, rule_id, notice_id, attachment_id, old_report = archived_joint_report

        # 将正文第八条改成只适用于甲方。
        new_notice, msg = service.amend_evidence(notice_id, {
            "条款原文": "甲方解除合同的通知方式仅适用于甲方。",
            "适用主体": [PARTY_A],
        })
        assert not msg
        assert new_notice["id"] != notice_id
        assert new_notice["有效版本"] == 2
        old_notice = next(e for e in service.list_evidence(CONTRACT) if e["id"] == notice_id)
        assert old_notice["当前有效"] is False

        # 旧引用先因目标条款失效而待认定，旧联合证据不能被新筛查采用。
        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        assert item["判定"] == PENDING
        assert item["候选"] == []
        assert "已失效" in item["待认定清单"][0]["问题"]

        # 乙方附件重新援引新版本第八条，但通知方式已只适用于甲方，仍不能覆盖。
        new_attachment, msg = service.amend_evidence(attachment_id, {
            "援引目标id": new_notice["id"], "援引条款": "正文第八条(第二版)"
        })
        assert not msg
        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        assert item["判定"] == PENDING
        assert item["候选"] == []
        assert "不适用于乙方" in item["待认定清单"][0]["问题"]

        # 原报告仍按旧模板、旧原文与旧引用回查，判定保持已经覆盖。
        old_report = service.get_report(old_report["id"])
        old_item = verdict_for(old_report, rule_id)
        assert old_item["判定"] == COVERED
        snapshot = old_report["模板快照"][0]
        assert snapshot["模板版本"] == "v1"
        finding = old_report["认定记录"][0]
        archived_notice = next(
            e for e in finding["证据快照"] if e["id"] == notice_id
        )
        assert archived_notice["适用主体"] == [PARTY_A, PARTY_B]
        assert archived_notice["有效版本"] == 1
        assert finding["引用关系"]["权利材料id"] == attachment_id
        # 版本链完整，可从新版回溯旧版原文。
        assert new_attachment["历史版本id"] == attachment_id
        assert new_notice["历史版本id"] == notice_id


class TestEvidenceBoundaries:
    def test_party_a_material_cannot_join_party_b_attachment(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        notice_id = party_a_notice(service)
        # 乙方附件明确援引甲方正文第八条；引用目标归属虽为甲方，
        # 但其通知方式适用主体包含乙方，且权利材料是乙方的。
        attachment_id = party_b_attachment(
            service, target_id=notice_id, ref_text="正文第八条"
        )
        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        candidate = item["候选"][0]
        assert candidate["类型"] == "联合证据"

        # 若把援引目标改成另一异主体且通知不适用乙方的材料，则候选不成立。
        other, _ = service.register_evidence({
            "合同编号": CONTRACT,
            "材料名称": "甲方内部送达规则",
            "归属主体": PARTY_A,
            "条款来源": "内部制度",
            "条款编号": "内规3号",
            "条款原文": "甲方内部文件送达仅在甲方部门之间生效。",
            "含通知方式": True,
            "适用主体": [PARTY_A],
        })
        service.amend_evidence(attachment_id, {
            "援引目标id": other["id"], "援引条款": "内规3号"
        })
        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        assert item["判定"] == PENDING
        assert item["候选"] == []

    def test_single_material_with_both_elements_still_needs_recognition(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        entry, missing = service.register_evidence({
            "合同编号": CONTRACT,
            "材料名称": "乙方完整解除条款",
            "归属主体": PARTY_B,
            "条款来源": "补充协议",
            "条款编号": "补协第4条",
            "条款原文": "乙方有权解除合同，并应提前七日以EMS书面通知甲方。",
            "权利内容": "解除权",
            "含通知方式": True,
            "适用主体": [PARTY_B],
        })
        assert not missing
        screening = service.run_screening(CONTRACT)
        item = verdict_for(screening, rule_id)
        # 机器侧不自行判覆盖，单一材料同样进入待认定。
        assert item["判定"] == PENDING
        report, _ = service.create_report(CONTRACT, screening["id"])
        finding, msg = service.adopt_finding(
            report["id"], rule_id, [entry["id"]], "法务"
        )
        assert not msg
        assert finding["认定类型"] == "单一材料"
        report = service.get_report(report["id"])
        assert verdict_for(report, rule_id)["判定"] == COVERED

    def test_archived_report_blocks_new_findings_and_corrections(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        notice_id = party_a_notice(service)
        attachment_id = party_b_attachment(
            service, target_id=notice_id, ref_text="正文第八条"
        )
        screening = service.run_screening(CONTRACT)
        report, _ = service.create_report(CONTRACT, screening["id"])
        service.adopt_finding(report["id"], rule_id, [attachment_id, notice_id], "法务")
        service.run_report_action(report["id"], "提交确认", "法务")
        service.run_report_action(report["id"], "归档报告", "法务")

        _finding, msg = service.adopt_finding(
            report["id"], rule_id, [attachment_id, notice_id], "法务"
        )
        assert "归档" in msg
        _record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert "归档" in msg

        # 重新打开后可继续核定，但已覆盖义务仍不能重复补正。
        reopened, msg = service.run_report_action(report["id"], "重新打开", "法务")
        assert not msg
        assert reopened["状态"] == "已重开"
        _record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert "覆盖" in msg

    def test_pending_list_keeps_unresolved_obligations(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        party_a_notice(service)
        party_b_attachment(service)
        pending = service.pending_list(CONTRACT)
        assert len(pending) == 1
        assert pending[0]["规则id"] == rule_id
        assert pending[0]["待认定清单"]

    def test_correction_then_resubmit_blocks_second_correction(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        # 初始确实缺失，先签发一份补正。
        screening = service.run_screening(CONTRACT)
        assert verdict_for(screening, rule_id)["判定"] == MISSING
        report, _ = service.create_report(CONTRACT, screening["id"])
        first, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert not msg and first
        report = service.get_report(report["id"])
        assert len(report["补正记录"]) == 1

        # 补交乙方有效附件并明确援引第八条，被采用后义务覆盖。
        notice_id = party_a_notice(service)
        attachment_id = party_b_attachment(
            service, target_id=notice_id, ref_text="正文第八条"
        )
        _finding, msg = service.adopt_finding(
            report["id"], rule_id, [attachment_id, notice_id], "法务"
        )
        assert not msg
        # 补交有效且被采用后，不能继续发同一义务的补正。
        _record, msg = service.issue_correction(report["id"], rule_id, "法务")
        assert "覆盖" in msg
        report = service.get_report(report["id"])
        assert len(report["补正记录"]) == 1

    def test_report_snapshot_independent_of_later_screening(self, isolated_db):
        service, _store = isolated_db
        rule_id = make_rule(service)
        party_a_notice(service)
        first_screening = service.run_screening(CONTRACT)
        report, _ = service.create_report(CONTRACT, first_screening["id"])
        assert verdict_for(report, rule_id)["判定"] == MISSING

        # 之后新增乙方附件并再次筛查，已生成报告的判定不被自动改写。
        party_b_attachment(service)
        service.run_screening(CONTRACT)
        report = service.get_report(report["id"])
        assert verdict_for(report, rule_id)["判定"] == MISSING
        assert report["筛查记录id"] == first_screening["id"]


def test_service_singleton_wired():
    assert coverage_service is not None
