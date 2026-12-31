"""Reproducible synthetic evidence generator for Room 03 (03-A / 03-B / 03-C).

Run from the room3 repository root:
    .\\.venv\\Scripts\\python.exe -B -m tasks.03.evidence.tools.make_evidence
or:
    PYTHONPATH=clinical-crf-to-cdisc .\\.venv\\Scripts\\python.exe -B tasks/03/evidence/tools/make_evidence.py

Only synthetic DOCX built in-memory with python-docx and an isolated SQLite DB are used.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from contextlib import closing
from io import BytesIO
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "clinical-crf-to-cdisc"))

from crf import contracts, freeze, standards, storage  # noqa: E402
from crf.auto_review import screen  # noqa: E402
from crf.coverage import check_coverage  # noqa: E402
from crf.workflow import decide, intake, snapshot  # noqa: E402

EVIDENCE = ROOT / "tasks" / "03" / "evidence"
SYNTHETIC = EVIDENCE / "synthetic"
SCENARIOS = EVIDENCE / "scenarios"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def docx_bytes(builder) -> bytes:
    doc = Document()
    builder(doc)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def synthetic_files() -> dict[str, bytes]:
    """Create only synthetic DOCX inputs; original UAT files are never modified."""
    two_visits = docx_bytes(lambda d: [
        (d.add_heading("访视1", 1), d.add_paragraph("体重：___ kg")),
        (d.add_heading("访视2", 1), d.add_paragraph("体重：___ kg")),
    ])

    def matrix_doc(d):
        table = d.add_table(rows=2, cols=3)
        table.cell(0, 0).text = "项目"
        table.cell(0, 1).text = "基线"
        table.cell(0, 2).text = "访视2"
        table.cell(1, 0).text = "体重(kg)"
        table.cell(1, 1).text = "___"
        table.cell(1, 2).text = "___"
        d.add_paragraph("是否合并用药？")
        d.add_paragraph("□是")
        d.add_paragraph("□否")

    matrix = docx_bytes(matrix_doc)

    def form_a(d):
        d.add_paragraph("表单：生命体征")
        d.add_heading("访视1", 1)
        d.add_paragraph("身高：___ cm")
        d.add_paragraph("体重：___ kg")
        d.add_paragraph("测量日期：YYYY-MM-DD")

    def form_b(d):
        d.add_paragraph("表单：随访记录")
        d.add_heading("访视2", 1)
        d.add_paragraph("体重：___ kg")

    return {
        "合成-01-两访视体重.docx": two_visits,
        "合成-02-矩阵多来源与链接选项.docx": matrix,
        "合成-03A-生命体征.docx": docx_bytes(form_a),
        "合成-03B-随访体重.docx": docx_bytes(form_b),
    }


def run_case(name: str, files: list[tuple[str, bytes]], study: str,
             frozen_event: dict | None = None, frozen_events: list | None = None):
    folder = SCENARIOS / name
    folder.mkdir(parents=True, exist_ok=True)
    with closing(storage.connect(":memory:")) as db:
        freeze.init(db)
        standards.init(db)
        sid = intake(db, study, files)
        before = snapshot(db, sid)
        before["coverage"] = check_coverage(before, files)
        before["standards"] = standards.profile(db, sid)
        write_json(folder / "01-before-v1.json", before)

        contract = contracts.from_snapshot(before, frozen_ref=frozen_event,
                                           frozen_events=frozen_events)
        report = contracts.validate(contract, expect_sources=contracts.source_identities(before),
                                    frozen_events=frozen_events)
        after = contract.model_dump()
        write_json(folder / "02-after-contract.json", after)
        write_json(folder / "03-validation.json", report)

        diff_migrate = contracts.diff_sources(before, after)
        write_json(folder / "04-diff-before-after.json", diff_migrate)
        if not diff_migrate["equal"] or not diff_migrate["primary_equal"]:
            raise AssertionError(f"{name}: 迁移前后来源集合不一致: {diff_migrate}")

        roundtrip = contracts.to_snapshot(contract)
        write_json(folder / "05-roundtrip-v1.json", roundtrip)
        diff_roundtrip = contracts.diff_sources(before, roundtrip)
        write_json(folder / "06-diff-before-roundtrip.json", diff_roundtrip)
        if not diff_roundtrip["equal"] or not diff_roundtrip["primary_equal"]:
            raise AssertionError(f"{name}: 回导前后来源集合不一致: {diff_roundtrip}")

        # Contract -> contract idempotence
        again = contracts.from_snapshot(after)
        if again.model_dump() != after:
            raise AssertionError(f"{name}: 契约规范化非幂等")

        # Scenario-specific assertions
        observations = {}
        if name == "scenario-01-two-visits":
            assert len(contract.points) == 1
            primary = [x for x in contract.links if x.role == "PRIMARY"]
            assert len(primary) == 2
            visits = sorted(contract.scenes[x.scene_id].visit for x in primary)
            assert visits == ["访视1", "访视2"]
            observations = {
                "canonical_points": len(contract.points),
                "visits": visits,
                "primary_source_locations": sorted(contract.sources[x.source_id].location
                                                   for x in primary),
                "empty_mapping_status": sorted(p.submission_status for p in contract.points.values()),
            }
        elif name == "scenario-02-scene-multi-source":
            by_field = {p.field: p for p in contract.points.values()}
            weight = by_field["体重"]
            drug = by_field["是否合并用药"]
            role_by_scene: dict[str, list[str]] = {}
            for link in contract.links:
                if link.dp_id in (weight.dp_id, drug.dp_id):
                    role_by_scene.setdefault(link.scene_id, []).append(link.role)
            assert sorted(sorted(roles) for roles in role_by_scene.values()) == [
                ["HEADER", "LABEL", "PRIMARY"], ["HEADER", "LABEL", "PRIMARY"],
                ["LINKED", "LINKED", "PRIMARY"],
            ]
            observations = {
                "weight_field": weight.field,
                "weight_unit": weight.unit,
                "weight_visits": sorted(s.visit for s in contract.scenes.values()
                                        if any(x.scene_id == s.scene_id and x.dp_id == weight.dp_id
                                               and x.role == "PRIMARY" for x in contract.links)),
                "scene_roles": {sid_: sorted(roles) for sid_, roles in role_by_scene.items()},
                "drug_options": drug.response_options,
            }
        elif name == "scenario-03-legacy-frozen":
            data, review = screen(db, sid, files)
            weight_keys = sorted(k for k, p in data["points"].items() if p["FIELD"] == "体重")
            assert len(weight_keys) == 2
            script = next(p for p in storage.load(db, sid).points.values() if p.FIELD == "身高")
            contracts.validate(contracts.from_snapshot(data))
            # Two provisional weight points -> one canonical after human merge decision.
            a, b = (storage.load(db, sid).points[k] for k in weight_keys)
            decide(db, sid, b, a, "DM", "跨访视同一体重概念，单位均为 kg")
            refreshed_a = storage.load(db, sid).points[weight_keys[0]]
            decide(db, sid, refreshed_a, refreshed_a, "DM", "确认保留规范体重数据点及两条跨访视来源")
            current = snapshot(db, sid)
            current["coverage"] = check_coverage(current, files)
            current["standards"] = standards.profile(db, sid)
            v = freeze.freeze(db, sid, current, "DM", "核查完毕冻结 V1")
            event = db.execute(
                "SELECT version,action,actor,reason,created,sha256 FROM registry_event WHERE study=? AND version=?",
                (sid, v)).fetchone()
            frozen_ref = dict(zip(("version", "action", "actor", "reason", "created", "sha256"), event))
            frozen_ref["study"] = current["study"]
            frozen_ref["batch"] = current["batch"]
            legacy = freeze.read(db, sid, v)
            trusted_events = [e.model_dump() for e in contracts.frozen_events_from_db(db, sid)]
            assert trusted_events and trusted_events[0]["sha256"] == frozen_ref["sha256"]
            write_json(folder / "01-before-v1.json", legacy)
            write_json(folder / "00-frozen-event.json", frozen_ref)
            write_json(folder / "00-frozen-events.json", trusted_events)

            frozen_contract = contracts.from_snapshot(legacy, frozen_ref=frozen_ref,
                                                      frozen_events=trusted_events)
            # 独立事件源：从单独落盘的 registry_event FREEZE 导出文件重新读取。
            independent_events = json.loads(
                (folder / "00-frozen-events.json").read_text(encoding="utf-8"))
            frozen_report = contracts.validate(frozen_contract,
                                               expect_sources=contracts.source_identities(legacy),
                                               frozen_events=independent_events)
            frozen_after = frozen_contract.model_dump()
            write_json(folder / "02-after-contract.json", frozen_after)
            write_json(folder / "03-validation.json", frozen_report)
            diff_migrate = contracts.diff_sources(legacy, frozen_after)
            write_json(folder / "04-diff-before-after.json", diff_migrate)
            assert diff_migrate["equal"] and diff_migrate["primary_equal"]
            frozen_roundtrip = contracts.to_snapshot(frozen_contract)
            write_json(folder / "05-roundtrip-v1.json", frozen_roundtrip)
            diff_roundtrip = contracts.diff_sources(legacy, frozen_roundtrip)
            write_json(folder / "06-diff-before-roundtrip.json", diff_roundtrip)
            assert diff_roundtrip["equal"] and diff_roundtrip["primary_equal"]

            # Verify old snapshot remains readable after unlock + edit + new freeze attempt cycle.
            freeze.unlock(db, sid, "DM", "修订身高")
            height = next(p for p in storage.load(db, sid).points.values() if p.FIELD == "身高")
            storage.edit(db, sid, height, "DM", "人工修订", UNIT="cm", REVIEW_STATUS="PENDING")
            assert freeze.read(db, sid, v) == legacy, "旧冻结快照被后续修订改写"
            canonical = [p for p in frozen_contract.points.values() if p.field == "体重"]
            assert len(canonical) == 1
            primary = [x for x in frozen_contract.links if x.dp_id == canonical[0].dp_id
                       and x.role == "PRIMARY"]
            docs = sorted(frozen_contract.sources[x.source_id].document for x in primary)
            assert len(docs) == 2 and len(set(docs)) == 2
            observations = {
                "frozen_version": v,
                "frozen_sha256": frozen_ref["sha256"],
                "canonical_weight_dp": canonical[0].dp_id,
                "weight_primary_sources": len(primary),
                "weight_source_documents": docs,
                "source_ids": frozen_contract.source_ids,
                "empty_mapping_status": sorted(p.submission_status for p in frozen_contract.points.values()),
                "old_snapshot_still_identical_after_unlock_edit": True,
            }
            contract = frozen_contract
            before = legacy
            after = frozen_after
            report = frozen_report
            diff_migrate = contracts.diff_sources(before, after)
            diff_roundtrip = contracts.diff_sources(before, frozen_roundtrip)
        write_json(folder / "07-observations.json", observations)
        return {
            "scenario": name,
            "study": study,
            "batch": contract.batch,
            "frozen_version": report["frozen_version"],
            "validation": report,
            "diff_migrate": diff_migrate,
            "diff_roundtrip": diff_roundtrip,
            "observations": observations,
        }


def run_rejections(source_folder: Path) -> dict:
    base = json.loads((source_folder / "02-after-contract.json").read_text(encoding="utf-8"))
    before = json.loads((source_folder / "01-before-v1.json").read_text(encoding="utf-8"))
    cases = {}

    bad_link = copy.deepcopy(base)
    bad_link["links"][0]["source_id"] = "SRC_dangling_reference_for_test"
    cases["dangling_link_source"] = _capture(lambda: contracts.validate(bad_link))

    bad_source_ids = copy.deepcopy(base)
    bad_source_ids["source_ids"]["DP_ghost"] = "DP_does_not_exist"
    cases["dangling_source_ids"] = _capture(lambda: contracts.validate(bad_source_ids))

    bad_rule = copy.deepcopy(base)
    bad_rule["links"][0]["rule_ref"] = "RULE:UNREGISTERED_V9"
    cases["dangling_rule_ref"] = _capture(lambda: contracts.validate(bad_rule))

    empty_mapping_not_submitted = copy.deepcopy(base)
    empty_mapping_not_submitted["points"][next(iter(empty_mapping_not_submitted["points"]))][
        "submission_status"] = "NOT_SUBMITTED"
    cases["empty_mapping_not_submitted"] = _capture(
        lambda: contracts.validate(empty_mapping_not_submitted))

    no_decision = copy.deepcopy(base)
    target = next(iter(no_decision["points"].values()))
    target["submission_status"] = "SUBMITTED"
    target["mappings"] = [{
        "STANDARD": "CDASHIG", "VERSION": "2.3", "DOMAIN": "VS",
        "VARIABLE": "VSSTRESN", "MAPPING_TYPE": "DIRECT", "MAPPING_RATIONALE": "合成样例",
    }]
    cases["submitted_without_decision"] = _capture(lambda: contracts.validate(no_decision))

    mismatch = copy.deepcopy(base)
    fabricated = copy.deepcopy(next(iter(mismatch["sources"].values())))
    fabricated["source_id"] = "SRC_fabricated_source_for_test"
    fabricated["location"] = "D_FAKE#/w:document/w:body/w:p[999]"
    mismatch["sources"][fabricated["source_id"]] = fabricated
    mismatch["blocks"].append({
        "location": fabricated["location"], "text": "合成注入块", "page": 1,
        "table": "", "type": "paragraph", "context": {},
    })
    cases["source_set_mismatch"] = _capture(
        lambda: contracts.validate(mismatch, expect_sources=contracts.source_identities(before)))

    assert all(item["code"] for item in cases.values())
    assert cases["empty_mapping_not_submitted"]["code"] == "EMPTY_MAPPING_NOT_SUBMITTED"
    assert cases["submitted_without_decision"]["code"] == "EMPTY_MAPPING_NOT_SUBMITTED"
    assert cases["source_set_mismatch"]["code"] == "SOURCE_SET_MISMATCH"
    assert cases["dangling_link_source"]["code"] == "DANGLING_REFERENCE"
    assert cases["dangling_source_ids"]["code"] == "DANGLING_REFERENCE"
    assert cases["dangling_rule_ref"]["code"] == "DANGLING_REFERENCE"

    # R03-02: 冻结版本 / 摘要必须与可信 registry_event FREEZE 行一致。
    bad_version = copy.deepcopy(base)
    bad_version["frozen_ref"]["version"] = 999999
    cases["frozen_version_mismatch"] = _capture(lambda: contracts.validate(bad_version))
    bad_digest = copy.deepcopy(base)
    bad_digest["frozen_ref"]["sha256"] = "0" * 64
    cases["frozen_digest_mismatch"] = _capture(lambda: contracts.validate(bad_digest))

    # R03-03: link_id 与业务关联组合重复均拒绝。
    dup_link = copy.deepcopy(base)
    dup_link["links"].append(copy.deepcopy(dup_link["links"][0]))
    cases["duplicate_primary_link"] = _capture(lambda: contracts.validate(dup_link))
    dup_business = copy.deepcopy(base)
    altered = copy.deepcopy(dup_business["links"][0])
    altered["source_id"] = next(sid_ for sid_ in dup_business["sources"]
                                if sid_ != altered["source_id"])
    dup_business["links"].append(altered)
    cases["duplicate_link_id_new_business"] = _capture(lambda: contracts.validate(dup_business))

    assert cases["frozen_version_mismatch"]["code"] == "FROZEN_EVENT_MISMATCH"
    assert cases["frozen_digest_mismatch"]["code"] == "FROZEN_EVENT_MISMATCH"
    assert cases["duplicate_primary_link"]["code"] == "DUPLICATE_LINK"
    assert cases["duplicate_link_id_new_business"]["code"] == "DUPLICATE_LINK"

    # R03-02 复审：内嵌事件与引用同步改写不得自证 VERIFIED；外部事件冲突必须拒绝。
    independent_events = json.loads(
        (source_folder / "00-frozen-events.json").read_text(encoding="utf-8"))
    paired = copy.deepcopy(base)
    paired["frozen_ref"]["version"] = paired["frozen_events"][0]["version"] = 999999
    paired_no_external = contracts.validate(paired)
    assert paired_no_external["status"] == "UNVERIFIED"
    assert paired_no_external["frozen_event_verification"] == "UNVERIFIED"
    assert paired_no_external["frozen_event_internal_consistency"] == "MATCH"
    cases["paired_version_external_conflict"] = _capture(
        lambda: contracts.validate(paired, frozen_events=independent_events))
    assert cases["paired_version_external_conflict"]["code"] == "FROZEN_EVENT_MISMATCH"
    write_json(EVIDENCE / "rejections.json", cases)
    write_json(EVIDENCE / "r03_02_independent_check.json", {
        "external_events_source": "scenarios/scenario-03-legacy-frozen/00-frozen-events.json",
        "original_without_external": contracts.validate(base),
        "original_with_empty_external": contracts.validate(base, frozen_events=[]),
        "original_with_external": contracts.validate(base, frozen_events=independent_events),
        "paired_version_without_external": paired_no_external,
        "paired_version_external_conflict": cases["paired_version_external_conflict"],
    })

    # Positive human decision: NOT_SUBMITTED with empty mapping is allowed only with explicit rationale,
    # and R03-01 requires the full decision to survive export -> re-import.
    human = copy.deepcopy(base)
    dp = next(iter(human["points"]))
    human["points"][dp]["submission_status"] = "NOT_SUBMITTED"
    decision = {
        "status": "NOT_SUBMITTED", "actor": "DM",
        "reason": "合成样例：人工判定该采集字段不进入下游 SDTM",
        "basis": ["STUDY_WORKFLOW.md §后续阶段约束"],
        "rule_ref": "RULE:SUBMISSION_DECISION_V1",
    }
    human["points"][dp]["submission_decision"] = decision
    positive = contracts.validate(human, frozen_events=independent_events)
    exported = contracts.to_snapshot(contracts.from_snapshot(human))
    reimported = contracts.from_snapshot(exported)
    roundtrip_ok = reimported.points[dp].submission_decision == contracts.SubmissionDecision.model_validate(decision)
    assert roundtrip_ok, "R03-01: NOT_SUBMITTED 人工依据往返丢失"
    roundtrip_validation = contracts.validate(reimported, frozen_events=independent_events)
    write_json(EVIDENCE / "positive_decision.json", {
        "point": dp, "submission_status": "NOT_SUBMITTED",
        "mappings": human["points"][dp]["mappings"], "validation": positive,
        "exported_decision": exported["points"][dp].get("submission_decision"),
        "roundtrip_decision": reimported.points[dp].submission_decision.model_dump(),
        "roundtrip_validation": roundtrip_validation,
    })
    return cases


def _capture(fn) -> dict:
    try:
        fn()
    except contracts.ContractError as exc:
        return {"code": exc.code, "details": exc.details}
    raise AssertionError("反例未被拦截")


def main() -> None:
    files = synthetic_files()
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, payload in files.items():
        (SYNTHETIC / name).write_bytes(payload)
        manifest[name] = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
    write_json(SYNTHETIC / "manifest.json", manifest)

    results = []
    results.append(run_case("scenario-01-two-visits",
                            [("合成-01-两访视体重.docx", files["合成-01-两访视体重.docx"])],
                            "R03-SYN-01"))
    results.append(run_case("scenario-02-scene-multi-source",
                            [("合成-02-矩阵多来源与链接选项.docx",
                              files["合成-02-矩阵多来源与链接选项.docx"])],
                            "R03-SYN-02"))
    results.append(run_case("scenario-03-legacy-frozen", [
        ("合成-03A-生命体征.docx", files["合成-03A-生命体征.docx"]),
        ("合成-03B-随访体重.docx", files["合成-03B-随访体重.docx"]),
    ], "R03-SYN-03"))
    rejections = run_rejections(SCENARIOS / "scenario-03-legacy-frozen")
    write_json(EVIDENCE / "summary.json", {
        "contract_version": contracts.CONTRACT_VERSION,
        "synthetic_inputs": manifest,
        "scenarios": results,
        "rejections": rejections,
    })
    print(json.dumps({
        "scenarios": [r["scenario"] for r in results],
        "source_set_equal": all(r["diff_migrate"]["equal"] and r["diff_roundtrip"]["equal"]
                                for r in results),
        "rejections": {k: v["code"] for k, v in rejections.items()},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
