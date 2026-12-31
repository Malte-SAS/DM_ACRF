"""Room 03 · 统一数据点与来源契约：正例、反例与迁移回归测试。"""
from __future__ import annotations

import copy
import json
from contextlib import closing
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from crf import contracts, freeze, standards, storage
from crf.auto_review import screen
from crf.coverage import check_coverage
from crf.workflow import decide, intake, snapshot


def _docx(builder) -> bytes:
    doc = Document()
    builder(doc)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _two_visits() -> list[tuple[str, bytes]]:
    data = _docx(lambda d: [
        (d.add_heading("访视1", 1), d.add_paragraph("体重：___ kg")),
        (d.add_heading("访视2", 1), d.add_paragraph("体重：___ kg")),
    ])
    return [("合成-两访视.docx", data)]


def _matrix_and_options() -> list[tuple[str, bytes]]:
    def build(d):
        table = d.add_table(rows=2, cols=3)
        for cell, text in zip(table.rows[0].cells, ("项目", "基线", "访视2")):
            cell.text = text
        for cell, text in zip(table.rows[1].cells, ("体重(kg)", "___", "___")):
            cell.text = text
        d.add_paragraph("是否合并用药？")
        d.add_paragraph("□是")
        d.add_paragraph("□否")
    return [("合成-矩阵与选项.docx", _docx(build))]


def _two_documents() -> list[tuple[str, bytes]]:
    a = _docx(lambda d: [
        d.add_paragraph("表单：生命体征"),
        d.add_heading("访视1", 1),
        d.add_paragraph("身高：___ cm"),
        d.add_paragraph("体重：___ kg"),
        d.add_paragraph("测量日期：YYYY-MM-DD"),
    ])
    b = _docx(lambda d: [
        d.add_paragraph("表单：随访记录"),
        d.add_heading("访视2", 1),
        d.add_paragraph("体重：___ kg"),
    ])
    return [("合成-A.docx", a), ("合成-B.docx", b)]


def _build(db, files, study="R03-TEST"):
    freeze.init(db)
    standards.init(db)
    return intake(db, study, files)


# --- 03-A 契约定义与样例 ---

def test_contract_relation_keys_and_example():
    """03-A: 主外键、确定性键与 JSON 样例可序列化。"""
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _matrix_and_options())
        before = snapshot(db, sid)
        contract = contracts.from_snapshot(before)
        payload = contract.model_dump()
        assert json.loads(json.dumps(payload, ensure_ascii=False)) == payload
        assert payload["contract_version"] == contracts.CONTRACT_VERSION
        assert contracts.source_id_for("S", "/w:p[1]") == contracts.source_id_for("S", "/w:p[1]")
        assert contracts.scene_id_for("S", "V1", "F", "S") != contracts.scene_id_for("S", "V2", "F", "S")
        for link in contract.links:
            assert link.dp_id in contract.points
            assert link.scene_id in contract.scenes
            assert link.source_id in contract.sources
            assert link.rule_ref in {r["rule_id"] for r in contract.rules}
        assert {"PRIMARY", "LABEL", "HEADER", "LINKED"} <= {x.role for x in contract.links}
        assert set(contract.null_semantics) >= {"mappings", "SUBMISSION_STATUS", "SOURCE_PAGE"}
        report = contracts.validate(contract, expect_sources=contracts.source_identities(before))
        assert report["status"] == "PASS"


def test_coordinate_system_and_rule_basis():
    """03-A: 页面坐标为估计值，主键为 doc_id#xpath；规则依据登记完整。"""
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _matrix_and_options())
        contract = contracts.from_snapshot(snapshot(db, sid))
        primary = [x for x in contract.links if x.role == "PRIMARY"]
        assert len(primary) == 3
        for link in primary:
            atom = contract.sources[link.source_id]
            assert atom.location == atom.document + "#" + atom.xpath
            assert atom.page_estimated is True
            assert atom.page is None or atom.page >= 1
            if atom.table:
                assert atom.row is not None and atom.column is not None  # 表格坐标可回投
        rule_ids = {r["rule_id"] for r in contract.rules}
        assert contracts.RULE_VERSION in rule_ids
        assert "RULE:SUBMISSION_DECISION_V1" in rule_ids


# --- 03-B 场景与旧快照读入再导出 ---

def test_same_field_two_visits_keeps_two_sources():
    """验收 1: 同字段跨访视保留两条来源。"""
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _two_visits())
        before = snapshot(db, sid)
        contract = contracts.from_snapshot(before)
        assert len(contract.points) == 1
        primary = [x for x in contract.links if x.role == "PRIMARY"]
        assert len(primary) == 2
        assert len({contract.sources[x.source_id].location for x in primary}) == 2
        assert sorted(contract.scenes[x.scene_id].visit for x in primary) == ["访视1", "访视2"]
        assert contracts.diff_sources(before, contract.model_dump())["primary_equal"] is True
        assert contracts.validate(contract)["counts"]["primary_links"] == 2


def test_one_scene_multiple_sources():
    """03-B: 一场景多来源（主提示 + 标签/表头 + 链接选项）。"""
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _matrix_and_options())
        contract = contracts.from_snapshot(snapshot(db, sid))
        roles = {}
        for link in contract.links:
            roles.setdefault(link.scene_id, set()).add(link.role)
        assert {"PRIMARY", "LABEL", "HEADER"} in roles.values()
        assert {"PRIMARY", "LINKED"} in roles.values()
        assert any(len(r) >= 3 for r in roles.values())


@pytest.mark.parametrize("files", [_two_visits(), _matrix_and_options(), _two_documents()],
                         ids=["two-visits", "scene-multi-source", "cross-document"])
def test_old_snapshot_migrate_roundtrip_source_set_identical(files):
    """验收 2 / 03-B、03-C: 旧快照读入再导出，来源集合完全相同且幂等。"""
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, files)
        before = snapshot(db, sid)
        contract = contracts.from_snapshot(before)
        after = contract.model_dump()
        diff1 = contracts.diff_sources(before, after)
        assert diff1["equal"] and diff1["primary_equal"]
        assert diff1["added"] == [] and diff1["removed"] == []
        reexport = contracts.to_snapshot(contract)
        diff2 = contracts.diff_sources(before, reexport)
        assert diff2["equal"] and diff2["primary_equal"]
        assert reexport["batch"] == before["batch"]
        assert reexport["source_ids"] == before["source_ids"]
        assert {k: v["REVIEW_STATUS"] for k, v in reexport["points"].items()} == {
            k: v["REVIEW_STATUS"] for k, v in before["points"].items()}
        assert contracts.from_snapshot(after).model_dump() == after


def test_legacy_frozen_snapshot_readable_after_unlock_and_edit(tmp_path):
    """验收 2 / 03-B: 旧冻结快照经解锁与后续编辑后仍可读、可迁移并带 frozen_ref。"""
    files = _two_documents()
    dbpath = tmp_path / "room03.sqlite"
    with closing(storage.connect(dbpath)) as db:
        sid = _build(db, files)
        data, _ = screen(db, sid, files)
        weights = sorted(k for k, p in data["points"].items() if p["FIELD"] == "体重")
        alias, retained = (storage.load(db, sid).points[k] for k in weights)
        decide(db, sid, alias, retained, "DM", "跨访视同一体重概念")
        refreshed = storage.load(db, sid).points[weights[1]]
        decide(db, sid, refreshed, refreshed, "DM", "确认保留规范体重数据点")
        data = snapshot(db, sid)
        data["coverage"] = check_coverage(data, files)
        data["standards"] = standards.profile(db, sid)
        version = freeze.freeze(db, sid, data, "DM", "V1 冻结")
        row = db.execute("SELECT version,action,actor,reason,created,sha256 "
                         "FROM registry_event WHERE study=? AND version=?", (sid, version)).fetchone()
        ref = dict(zip(("version", "action", "actor", "reason", "created", "sha256"), row))
        ref.update(study=data["study"], batch=data["batch"])
        trusted_events = [e.model_dump() for e in contracts.frozen_events_from_db(db, sid)]
        legacy = freeze.read(db, sid, version)

        contract = contracts.from_snapshot(legacy, frozen_ref=ref, frozen_events=trusted_events)
        report = contracts.validate(contract, expect_sources=contracts.source_identities(legacy),
                                    frozen_events=trusted_events)
        assert report["frozen_version"] == 1
        assert report["frozen_event_verification"] == "VERIFIED"
        assert len(contract.frozen_ref.sha256) == 64
        assert contract.frozen_ref.sha256 == ref["sha256"]
        canonical = [p for p in contract.points.values() if p.field == "体重"]
        assert len(canonical) == 1
        primary = [x for x in contract.links if x.dp_id == canonical[0].dp_id and x.role == "PRIMARY"]
        assert len(primary) == 2
        assert len({contract.sources[x.source_id].document for x in primary}) == 2
        assert contracts.diff_sources(legacy, contracts.to_snapshot(contract))["equal"]

        freeze.unlock(db, sid, "DM", "修订身高")
        height = next(p for p in storage.load(db, sid).points.values() if p.FIELD == "身高")
        storage.edit(db, sid, height, "DM", "修订单位", UNIT="cm", REVIEW_STATUS="PENDING")
        assert freeze.read(db, sid, version) == legacy
        assert contracts.from_snapshot(freeze.read(db, sid, version), frozen_ref=ref,
                                       frozen_events=trusted_events).model_dump() == contract.model_dump()


# --- 03-C 反例、空映射语义与 CLI ---

def _base_contract():
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _two_documents())
        before = snapshot(db, sid)
        return before, contracts.from_snapshot(before).model_dump()


def test_empty_mapping_never_means_not_submitted():
    """验收 3: 空映射不等于不提交，NOT SUBMITTED 必须有人工依据。"""
    before, after = _base_contract()
    contract = contracts.validate(after)
    assert contract["counts"]["mappings"] == 0
    assert all(p["submission_status"] == "UNASSESSED" for p in after["points"].values())
    bad = copy.deepcopy(after)
    dp = next(iter(bad["points"]))
    bad["points"][dp]["submission_status"] = "NOT_SUBMITTED"
    with pytest.raises(contracts.ContractError) as exc:
        contracts.validate(bad)
    assert exc.value.code == "EMPTY_MAPPING_NOT_SUBMITTED"

    valid = copy.deepcopy(after)
    point = valid["points"][dp]
    point["submission_status"] = "NOT_SUBMITTED"
    point["submission_decision"] = {
        "status": "NOT_SUBMITTED", "actor": "DM", "reason": "人工判定无对应 SDTM 变量",
        "basis": ["STUDY_WORKFLOW.md §后续阶段约束"], "rule_ref": "RULE:SUBMISSION_DECISION_V1",
    }
    assert contracts.validate(valid)["submitted_points"] == [dp]
    no_actor = copy.deepcopy(valid)
    no_actor["points"][dp]["submission_decision"]["reason"] = ""
    with pytest.raises(contracts.ContractError) as exc2:
        contracts.validate(no_actor)
    assert exc2.value.code == "EMPTY_MAPPING_NOT_SUBMITTED"
    empty_submitted = copy.deepcopy(after)
    empty_submitted["points"][dp]["submission_status"] = "SUBMITTED"
    empty_submitted["points"][dp]["submission_decision"] = valid["points"][dp]["submission_decision"]
    empty_submitted["points"][dp]["submission_decision"]["status"] = "SUBMITTED"
    with pytest.raises(contracts.ContractError) as exc3:
        contracts.validate(empty_submitted)
    assert exc3.value.code == "EMPTY_MAPPING_NOT_SUBMITTED"


@pytest.mark.parametrize("mutation,expected_code", [
    (lambda d: d["links"][0].update(source_id="SRC_ghost"), "DANGLING_REFERENCE"),
    (lambda d: d["links"][0].update(scene_id="SC_ghost"), "DANGLING_REFERENCE"),
    (lambda d: d["links"][0].update(dp_id="DP_ghost"), "DANGLING_REFERENCE"),
    (lambda d: d["links"][0].update(rule_ref="RULE:GHOST"), "DANGLING_REFERENCE"),
    (lambda d: d["source_ids"].update({"DP_ghost": "DP_also_ghost"}), "DANGLING_REFERENCE"),
    (lambda d: d["sources"][next(iter(d["sources"]))].update(
        linked_locations=["D_GHOST#/w:document/w:body/w:p[99]"]), "DANGLING_REFERENCE"),
    (lambda d: next(iter(d["points"].values())).update(review_status="LINK:DP_ghost"),
     "DANGLING_REFERENCE"),
])
def test_dangling_references_rejected(mutation, expected_code):
    """03-C: 悬空引用必须报错而不是静默跳过。"""
    _, after = _base_contract()
    bad = copy.deepcopy(after)
    mutation(bad)
    with pytest.raises(contracts.ContractError) as exc:
        contracts.validate(bad)
    assert exc.value.code == expected_code
    assert exc.value.details


def test_source_set_mismatch_rejected():
    """03-C: 来源集合增删均报错，并给出差异明细。"""
    before, after = _base_contract()
    altered = copy.deepcopy(after)
    atom = copy.deepcopy(next(iter(altered["sources"].values())))
    atom["source_id"] = "SRC_injected"
    atom["location"] = "D_FAKE#/w:document/w:body/w:p[999]"
    altered["sources"][atom["source_id"]] = atom
    altered["blocks"].append({"location": atom["location"], "text": "注入", "page": 1,
                              "table": "", "type": "paragraph", "context": {}})
    with pytest.raises(contracts.ContractError) as exc:
        contracts.validate(altered, expect_sources=contracts.source_identities(before))
    assert exc.value.code == "SOURCE_SET_MISMATCH"
    assert any("新增" in detail for detail in exc.value.details)


def test_mapping_version_and_rationale_required():
    before, after = _base_contract()
    dp = next(iter(after["points"]))
    after["points"][dp]["mappings"] = [{
        "STANDARD": "CDASHIG", "VERSION": "9.9", "DOMAIN": "VS",
        "VARIABLE": "VSSTRESN", "MAPPING_TYPE": "DIRECT", "MAPPING_RATIONALE": "合成依据",
    }]
    with pytest.raises(contracts.ContractError):
        contracts.validate(after)
    after["points"][dp]["mappings"][0]["VERSION"] = before["versions"]["CDASHIG"]
    after["points"][dp]["mappings"][0]["MAPPING_RATIONALE"] = ""
    with pytest.raises(contracts.ContractError):
        contracts.validate(after)


def test_cli_migrate_export_validate_diff(tmp_path):
    """03-B/C: CLI 复现命令可用且前后来源集合一致。"""
    from crf.contracts import cli
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _two_visits())
        before = snapshot(db, sid)
    src = tmp_path / "before.json"
    after_p = tmp_path / "after.json"
    exported = tmp_path / "roundtrip.json"
    src.write_text(json.dumps(before, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["migrate", str(src), str(after_p)]) == 0
    assert cli.main(["validate", str(after_p)]) == 0
    assert cli.main(["export", str(after_p), str(exported)]) == 0
    assert json.loads(exported.read_text(encoding="utf-8"))["batch"] == before["batch"]
    assert cli.main(["diff", str(src), str(exported)]) == 0
    bad = tmp_path / "bad.json"
    payload = json.loads(after_p.read_text(encoding="utf-8"))
    payload["links"][0]["source_id"] = "SRC_missing"
    bad.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["validate", str(bad)]) == 1


# --- R03-01 ~ R03-03 审核整改回归用例 ---

def _with_frozen_event(doc: dict) -> tuple[dict, dict]:
    event = {
        "version": 1, "action": "FREEZE", "actor": "DM", "reason": "合成冻结",
        "created": "2026-12-31 00:00:00", "sha256": "a" * 64,
    }
    payload = copy.deepcopy(doc)
    payload["frozen_ref"] = {"study": payload["study"], "batch": payload["batch"], **event}
    payload["frozen_events"] = [event]
    return payload, event


def test_r03_01_not_submitted_decision_roundtrip():
    """R03-01: NOT_SUBMITTED 人工依据完整往返；旧数据缺失字段可读但不伪称已判定。"""
    _, after = _base_contract()
    dp = next(iter(after["points"]))
    decision = {
        "status": "NOT_SUBMITTED", "actor": "DM", "reason": "人工判定无对应 SDTM 变量",
        "basis": ["STUDY_WORKFLOW.md §后续阶段约束"], "rule_ref": "RULE:SUBMISSION_DECISION_V1",
    }
    after["points"][dp]["submission_status"] = "NOT_SUBMITTED"
    after["points"][dp]["submission_decision"] = decision
    assert contracts.validate(after)["submitted_points"] == [dp]

    exported = contracts.to_snapshot(after)
    assert exported["points"][dp]["submission_decision"] == decision
    reimported = contracts.from_snapshot(exported)
    assert reimported.points[dp].submission_status == "NOT_SUBMITTED"
    assert reimported.points[dp].submission_decision.model_dump() == decision
    assert contracts.validate(reimported)["submitted_points"] == [dp]

    legacy_missing = copy.deepcopy(exported)
    legacy_missing["points"][dp].pop("submission_decision")
    assert contracts.from_snapshot(legacy_missing).points[dp].submission_decision is None
    with pytest.raises(contracts.ContractError) as exc:
        contracts.validate(contracts.from_snapshot(legacy_missing))
    assert exc.value.code == "EMPTY_MAPPING_NOT_SUBMITTED"


def test_r03_02_frozen_version_and_digest_event_verification(tmp_path, capsys):
    """R03-02 复审：内嵌记录只检内部矛盾；只有独立可信事件才能 VERIFIED（API + CLI）。"""
    from crf.contracts import cli
    _, after = _base_contract()
    doc, event = _with_frozen_event(after)
    original_events = [dict(event)]

    # 无外部资料：内嵌一致也不得自证 VERIFIED
    unverified = contracts.validate(doc)
    assert unverified["status"] == "UNVERIFIED"
    assert unverified["frozen_event_verification"] == "UNVERIFIED"
    assert unverified["frozen_event_internal_consistency"] == "MATCH"
    assert unverified["frozen_event_source"] == "NONE"
    assert contracts.validate(doc, frozen_events=[])["status"] == "UNVERIFIED"

    # 独立匹配：显式提供可信事件才 VERIFIED / PASS
    ok = contracts.validate(doc, frozen_events=original_events)
    assert ok["status"] == "PASS"
    assert ok["frozen_event_verification"] == "VERIFIED"
    assert ok["frozen_event_source"] == "INDEPENDENT"

    # 内部矛盾：仅改引用版本
    bad_version = copy.deepcopy(doc)
    bad_version["frozen_ref"]["version"] = 999999
    with pytest.raises(contracts.ContractError) as exc:
        contracts.validate(bad_version)
    assert exc.value.code == "FROZEN_EVENT_MISMATCH"
    assert any("内部矛盾" in d and "frozen_ref.version=999999" in d for d in exc.value.details)

    # API 与内嵌同步改写：默认仍 UNVERIFIED，且外部原始事件判冲突
    paired = copy.deepcopy(doc)
    paired["frozen_ref"]["version"] = paired["frozen_events"][0]["version"] = 999999
    paired_report = contracts.validate(paired)
    assert paired_report["status"] == "UNVERIFIED"
    assert paired_report["frozen_event_verification"] == "UNVERIFIED"
    assert paired_report["frozen_event_internal_consistency"] == "MATCH"
    with pytest.raises(contracts.ContractError) as exc2:
        contracts.validate(paired, frozen_events=original_events)
    assert exc2.value.code == "FROZEN_EVENT_MISMATCH"
    assert any("外部" in d and "999999" in d for d in exc2.value.details)

    bad_digest = copy.deepcopy(doc)
    bad_digest["frozen_ref"]["sha256"] = "0" * 64
    with pytest.raises(contracts.ContractError) as exc3:
        contracts.validate(bad_digest)
    assert exc3.value.code == "FROZEN_EVENT_MISMATCH"
    with pytest.raises(contracts.ContractError) as exc4:
        contracts.validate(doc, frozen_events=[dict(event, study="OTHER")])
    assert exc4.value.code == "FROZEN_EVENT_MISMATCH"

    # CLI 与 API 同步：无外部资料 UNVERIFIED，--require-verified 返回 1
    src = tmp_path / "contract.json"
    events_file = tmp_path / "events.json"
    paired_file = tmp_path / "paired.json"
    src.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    events_file.write_text(json.dumps(original_events, ensure_ascii=False), encoding="utf-8")
    paired_file.write_text(json.dumps(paired, ensure_ascii=False), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["validate", str(src)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "UNVERIFIED"
    assert cli.main(["validate", str(src), "--require-verified"]) == 1
    capsys.readouterr()
    assert cli.main(["validate", str(src), "--frozen-events", str(events_file),
                     "--require-verified"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "PASS"
    assert cli.main(["validate", str(paired_file)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "UNVERIFIED"
    assert cli.main(["validate", str(paired_file), "--frozen-events", str(events_file)]) == 1


def test_r03_03_duplicate_link_rejected_while_many_to_many_preserved():
    """R03-03: link_id 与业务组合重复拒绝，合法一对多/多对多关联保留。"""
    with closing(storage.connect(":memory:")) as db:
        sid = _build(db, _matrix_and_options())
        doc = contracts.from_snapshot(snapshot(db, sid)).model_dump()
    assert contracts.validate(doc)["status"] == "PASS"

    dup_id = copy.deepcopy(doc)
    dup_id["links"].append(copy.deepcopy(dup_id["links"][0]))
    with pytest.raises(contracts.ContractError) as exc:
        contracts.validate(dup_id)
    assert exc.value.code == "DUPLICATE_LINK"
    assert any("link_id 重复" in d for d in exc.value.details)

    dup_business = copy.deepcopy(doc)
    clone = copy.deepcopy(dup_business["links"][0])
    clone["link_id"] = "LK_fabricated_unique_id"
    dup_business["links"].append(clone)
    with pytest.raises(contracts.ContractError) as exc2:
        contracts.validate(dup_business)
    assert exc2.value.code == "DUPLICATE_LINK"
    assert any("业务关联" in d for d in exc2.value.details)
