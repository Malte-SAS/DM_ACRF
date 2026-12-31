"""Room 02：中文业务问题审核卡片测试（三类卡片、合并/独立/暂缓、修订、冲突阻止、回归）。"""
from contextlib import closing
from io import BytesIO
from pathlib import Path
import json
import sqlite3

import pytest
from docx import Document
from streamlit.testing.v1 import AppTest

from crf import freeze, standards, storage
from crf.auto_review import ACTOR, queue, screen
from crf.coverage import check_coverage
from crf.workflow import intake, snapshot
from ui.questions import actions, build_card, conflict_reasons, pending_cards

ROOT = Path(__file__).resolve().parents[2]
UAT = ROOT / "UAT-01"
APP = ROOT / "exceptions_app.py"


def docx(*paragraphs):
    d = Document()
    for text in paragraphs:
        d.add_paragraph(text)
    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


def uat_files():
    return [(p.name, p.read_bytes()) for p in (UAT / "A-Matrix.docx", UAT / "B-Visit.docx")]


def db_init():
    db = storage.connect(":memory:")
    freeze.init(db)
    standards.init(db)
    return db


def screened(study, files):
    db = db_init()
    sid = intake(db, study, files)
    data, why = screen(db, sid, files)
    return db, sid, data, why, files


def metrics(ui):
    return [m.value for m in ui.metric]


def widget(ui, kind, label):
    return next(w for w in ui.get(kind) if w.label == label)


def click(ui, label):
    widget(ui, "button", label).click().run()
    assert not ui.exception


def visible_text(ui):
    """卡片区域可见文本（不含旧“拆分一次采集”展开面板里的来源路径）。"""
    parts = [m.value for m in ui.markdown] + [c.value for c in ui.caption]
    parts += [b.label for b in ui.button]
    parts += [r.label for r in ui.radio] + [str(o) for r in ui.radio for o in r.options]
    for select in ui.selectbox:
        if select.label in ("待审问题", "响应类型（单选或多选）"):
            parts += [str(o) for o in select.options]
    return "\n".join(parts)


@pytest.fixture
def ui_env(tmp_path, monkeypatch):
    dbpath = tmp_path / "room02.sqlite"
    real = storage.connect
    monkeypatch.setattr(storage, "connect", lambda path: real(dbpath))

    def open_ui(study, files):
        ui = AppTest.from_file(str(APP), default_timeout=60).run()
        ui.text_input[0].set_value(study)
        for name, blob in files:
            ui.file_uploader[0].upload(name, blob)
        ui.run()
        ui.button[0].click().run()
        assert not ui.exception
        return ui

    def open_db():
        return real(dbpath)

    return open_ui, open_db


def snap(open_db, sid=1):
    with closing(open_db()) as db:
        return snapshot(db, sid)


# ---------------------------------------------------------------------------
# 02-A 卡片契约与三类卡片（纯函数 + 状态机）
# ---------------------------------------------------------------------------

def test_card_contract_example_is_json_serialisable():
    files = uat_files()
    db, sid, data, why, _ = screened("CONTRACT", files)
    card = build_card(data, why, pending_cards(data, why)[0]["dp_id"])
    for key in ("dp_id", "kind", "kind_label", "field", "label", "status", "question",
                "suggestion", "reasons", "actions", "action_labels", "sides", "current",
                "point", "group", "conflicts", "merge_blocked", "merge_block_reason",
                "revise_kind"):
        assert key in card
    assert card["kind"] == "same_name" and card["field"] == "体重"
    assert card["actions"] == ["merge", "independent", "defer"]
    assert "同一采集概念" in card["question"]
    assert "保留哪一条" in card["suggestion"]
    json.dumps(card, ensure_ascii=False)
    # 卡片默认不暴露技术标识：标签仅含业务语言
    assert "DP_" not in card["label"]
    db.close()


def test_revised_unlisted_unit_can_be_confirmed_or_revised_again():
    """人工填写规则未收录的单位后，仍可确认或继续修订，不会被永久卡在修订表单。"""
    files = [("合成-非标单位.docx", docx("体重 ___"))]
    db, sid, data, why, _ = screened("SYN-UNIT2", files)
    card = pending_cards(data, why)[0]
    actions.revise_definition(db, sid, card["point"], "DM-丁", "按本地习惯单位填写", unit="斤")
    data2, why2 = screen(db, sid, files)
    card2 = pending_cards(data2, why2)[0]
    assert card2["kind"] == "missing_unit" and card2["status"] == "修订待审"
    assert card2["current"]["unit_label"] == "斤"
    assert card2["actions"] == ["revise", "independent", "defer"]
    assert "不在规则自动识别" in card2["question"]
    actions.confirm_independent(db, sid, card2["point"], "DM-丁", "已核对本地习惯单位")
    final = snapshot(db, sid)
    assert final["pending"] == 0 and final["points"][card["dp_id"]]["REVIEW_STATUS"] == "REVIEWED"
    assert len(final["history"]) == 2
    db.close()


def test_uat01_only_two_weight_cards_and_rule_history():
    files = uat_files()
    db, sid, data, why, _ = screened("UAT-R02-CARDS", files)
    summary = queue(data, why)
    assert [x["字段"] for x in summary if x["状态"] == "需人工"] == ["体重", "体重"]
    assert sum(x["状态"] == "规则通过" for x in summary) == 2
    assert sum(x["状态"] == "人工已审" for x in summary) == 0
    assert len(data["history"]) == 2 and all(h["actor"] == ACTOR for h in data["history"])
    cards = pending_cards(data, why)
    assert [c["kind"] for c in cards] == ["same_name", "same_name"]
    assert len({c["label"] for c in cards}) == 2 and all("DP_" not in c["label"] for c in cards)
    by_file = {side["file_label"]: side for side in cards[0]["sides"]}
    assert set(by_file) == {"A-Matrix.docx", "B-Visit.docx"}
    a, b = by_file["A-Matrix.docx"], by_file["B-Visit.docx"]
    assert (a["unit_label"], a["occurrence_count"]) == ("kg", 3)
    assert a["visits"] == ["筛选期", "基线期", "治疗结束"]
    assert [o["original"] for o in a["occurrences"]] == [
        "筛选期 · 体重（kg）：___", "基线期 · 体重（kg）：（空白）", "治疗结束 · 体重（kg）：___"]
    assert (b["unit_label"], b["occurrence_count"]) == ("kg", 1)
    assert [o["original"] for o in b["occurrences"]] == ["体重：___ kg"]
    assert cards[0]["conflicts"] == [] and not cards[0]["merge_blocked"]
    db.close()


def test_missing_unit_card_revise_or_defer_no_guess():
    files = [("合成-缺单位.docx", docx("体重 ___"))]
    db, sid, data, why, _ = screened("SYN-UNIT", files)
    cards = pending_cards(data, why)
    assert len(cards) == 1
    card = cards[0]
    assert card["kind"] == "missing_unit" and card["field"] == "体重"
    assert card["actions"] == ["revise", "defer"]
    assert card["current"]["unit_label"] == "未注明"
    assert card["current"]["occurrences"][0]["original"] == "体重 ___"
    assert "单位" in card["question"] and "不会猜测" in card["suggestion"]
    point = card["point"]
    with pytest.raises(ValueError):
        actions.revise_definition(db, sid, point, "DM", "x", unit="   ")
    with pytest.raises(ValueError):
        actions.revise_definition(db, sid, point, "", "x", unit="kg")
    # 暂缓后仍待审，仍可继续修订
    actions.defer(db, sid, point, "DM-甲", "单位待核对原件")
    after_defer = snapshot(db, sid)
    assert after_defer["pending"] == 1 and len(after_defer["history"]) == 1
    assert after_defer["points"][card["dp_id"]]["REVIEW_STATUS"] == "PENDING"
    assert after_defer["points"][card["dp_id"]]["REVISION"] == 2
    assert after_defer["points"][card["dp_id"]]["UNIT"] == ""
    deferred_card = pending_cards(*screen(db, sid, files))[0]
    assert deferred_card["kind"] == "missing_unit" and deferred_card["status"] == "暂缓待审"
    # 修订必须由人工明确填写；系统不预填
    actions.revise_definition(db, sid, deferred_card["point"], "DM-乙", "对照原件标注单位", unit="kg")
    revised = snapshot(db, sid)
    assert revised["pending"] == 1 and len(revised["history"]) == 2
    assert revised["points"][card["dp_id"]]["UNIT"] == "kg"
    assert revised["points"][card["dp_id"]]["REVIEW_STATUS"] == "PENDING"
    data2, why2 = screen(db, sid, files)
    data3, _ = screen(db, sid, files)
    assert data2 == data3  # 刷新稳定：不再自动通过、不新增历史
    assert data2["pending"] == 1 and len(data2["history"]) == 2
    assert data2["points"][card["dp_id"]] == revised["points"][card["dp_id"]]
    card2 = pending_cards(data2, why2)[0]
    assert card2["kind"] == "other" and card2["status"] == "修订待审"
    assert card2["actions"] == ["independent", "defer"]
    actions.confirm_independent(db, sid, card2["point"], "DM-乙", "已核对原文与单位")
    final = snapshot(db, sid)
    assert final["pending"] == 0 and len(final["history"]) == 3
    assert final["points"][card["dp_id"]]["REVIEW_STATUS"] == "REVIEWED"
    assert final["history"][-1]["actor"] == "DM-乙"
    assert [h["actor"] for h in final["history"]] == ["DM-甲", "DM-乙", "DM-乙"]
    db.close()


def test_missing_options_card_revise_or_defer_no_guess():
    files = [("合成-缺选项.docx", docx("是否用药 □是 □"))]
    db, sid, data, why, _ = screened("SYN-OPT", files)
    cards = pending_cards(data, why)
    assert len(cards) == 1
    card = cards[0]
    assert card["kind"] == "missing_options" and card["field"] == "是否用药"
    assert card["actions"] == ["revise", "defer"]
    assert card["point"]["RESPONSE_TYPE"] == "MULTIPLE"
    assert card["point"]["RESPONSE_OPTIONS"] == ["是", ""]
    assert "选项不完整" in card["question"] and "第 2 个选项框为空" in card["question"]
    assert "不会猜测" in card["suggestion"]
    point = card["point"]
    with pytest.raises(ValueError):
        actions.revise_definition(db, sid, point, "DM", "x", response_options=["是", "否"])
    with pytest.raises(ValueError):
        actions.revise_definition(db, sid, point, "DM", "x", response_type="SINGLE",
                                  response_options=["是"])
    with pytest.raises(ValueError):
        actions.revise_definition(db, sid, point, "DM", "x", response_type="UNKNOWN",
                                  response_options=["是", "否"])
    with pytest.raises(ValueError):
        actions.revise_definition(db, sid, point, "DM", "x", response_type="SINGLE",
                                  response_options=["是", "是"])
    assert snapshot(db, sid)["points"][card["dp_id"]]["REVISION"] == 1
    actions.revise_definition(db, sid, point, "DM-丙", "对照原件补全选项", response_type="SINGLE",
                              response_options=["是", "否"])
    revised = snapshot(db, sid)
    assert revised["pending"] == 1 and len(revised["history"]) == 1
    assert revised["points"][card["dp_id"]]["RESPONSE_TYPE"] == "SINGLE"
    assert revised["points"][card["dp_id"]]["RESPONSE_OPTIONS"] == ["是", "否"]
    assert revised["points"][card["dp_id"]]["REVISION"] == 2
    assert not any(q["code"] == "OPTIONS_INCOMPLETE" for q in revised["qc"])
    data2, why2 = screen(db, sid, files)
    data3, _ = screen(db, sid, files)
    assert data2 == data3
    assert data2["pending"] == 1 and len(data2["history"]) == 1
    assert data2["points"][card["dp_id"]] == revised["points"][card["dp_id"]]
    card2 = pending_cards(data2, why2)[0]
    assert card2["kind"] == "other" and card2["status"] == "修订待审"
    actions.confirm_independent(db, sid, card2["point"], "DM-丙", "已核对原文与选项")
    final = snapshot(db, sid)
    assert final["pending"] == 0 and len(final["history"]) == 2
    db.close()


def test_defer_keeps_pending_and_refresh_adds_no_history():
    files = uat_files()
    db, sid, data, why, _ = screened("UAT-R02-DEFER-DOMAIN", files)
    card = pending_cards(data, why)[0]
    with pytest.raises(ValueError):
        actions.defer(db, sid, card["point"], "", "x")
    with pytest.raises(ValueError):
        actions.defer(db, sid, card["point"], "DM", "  ")
    actions.defer(db, sid, card["point"], "DM-暂缓", "原文上下文待核对")
    after = snapshot(db, sid)
    assert after["pending"] == 2 and len(after["history"]) == 3
    point = after["points"][card["dp_id"]]
    assert point["REVIEW_STATUS"] == "PENDING" and point["REVISION"] == 2
    assert after["history"][-1]["reason"] == "暂缓：原文上下文待核对"
    assert after["history"][-1]["actor"] == "DM-暂缓"
    # 刷新两次：仍 2 待审 / 2 规则通过 / 0 人工已审，历史不新增
    first, why_first = screen(db, sid, files)
    second, why_second = screen(db, sid, files)
    assert first == second
    assert first["pending"] == after["pending"] and first["history"] == after["history"]
    assert first["points"] == after["points"]
    for refreshed, why_now in ((first, why_first), (second, why_second)):
        summary = queue(refreshed, why_now)
        assert sum(x["状态"] == "需人工" for x in summary) == 2
        assert sum(x["状态"] == "规则通过" for x in summary) == 2
        assert sum(x["状态"] == "人工已审" for x in summary) == 0
        assert len(refreshed["history"]) == 3
        assert refreshed["pending"] == 2
    refreshed_card = pending_cards(first, why_first)[0]
    assert refreshed_card["dp_id"] == card["dp_id"]
    assert refreshed_card["kind"] == "same_name" and refreshed_card["status"] == "暂缓待审"
    # 暂缓仍阻止冻结
    with pytest.raises(ValueError):
        freeze.freeze(db, sid, first | dict(coverage=check_coverage(first, files),
                                            standards=standards.profile(db, sid)), "DM", "x")
    # 暂缓后仍可确认独立
    actions.confirm_independent(db, sid, refreshed_card["point"], "DM-复核", "已核对为独立概念")
    assert snapshot(db, sid)["pending"] == 1
    db.close()


def test_conflict_blocks_merge_for_unit_type_and_options():
    cases = {
        "unit": ([("A.docx", docx("体重：___ kg")), ("B.docx", docx("体重：___ cm"))], "单位不一致"),
        "type": ([("A.docx", docx("是否用药：○是 ○否")), ("B.docx", docx("是否用药：□是 □否"))], "类型不一致"),
        "options": ([("A.docx", docx("状态：○是 ○否")), ("B.docx", docx("状态：○是 ○可能"))], "选项不一致"),
    }
    for name, (files, expected) in cases.items():
        db, sid, data, why, _ = screened("CONFLICT-" + name, files)
        cards = pending_cards(data, why)
        assert len(cards) == 2 and all(c["kind"] == "same_name" for c in cards)
        card = cards[0]
        assert card["merge_blocked"] and "merge" not in card["actions"]
        assert expected in card["merge_block_reason"]
        assert expected in card["suggestion"] and "不能归并" in card["suggestion"]
        assert "independent" in card["actions"] and "defer" in card["actions"]
        sides = card["sides"]
        assert conflict_reasons(sides) == card["conflicts"]
        retained, alias = card["group"][0], card["group"][1]
        with pytest.raises(ValueError):
            actions.merge_group(db, sid, retained, [alias], "DM", "尝试归并")
        state = snapshot(db, sid)
        assert state["pending"] == 2 and all(
            p["REVIEW_STATUS"] == "PENDING" for p in state["points"].values())
        assert len(state["history"]) == 0
        db.close()


# ---------------------------------------------------------------------------
# R02-01 回归：merge_group 多记录归并的原子性（三条记录成功 / 失败回滚）
# ---------------------------------------------------------------------------

def three_weight_files(third_unit="kg"):
    """三份内容不同的体重采集文件（各自独立访视标题，避免内容去重）。"""
    files = []
    for index, (name, unit) in enumerate((("A-Matrix.docx", "kg"),
                                          ("B-Visit.docx", "kg"),
                                          ("C-随访.docx", third_unit))):
        d = Document()
        d.add_heading(f"访视{index + 1}", 1)
        d.add_paragraph(f"体重：___ {unit}")
        buf = BytesIO()
        d.save(buf)
        files.append((name, buf.getvalue()))
    return files


def raw_state(db, sid):
    """数据库级原始快照：数据点、审核历史与版本事件，用于逐行核对回滚。"""
    return {
        "points": db.execute(
            "SELECT id, revision, payload FROM data_point WHERE study=? ORDER BY id",
            (sid,)).fetchall(),
        "history": db.execute(
            "SELECT * FROM review_history WHERE study=? ORDER BY rowid", (sid,)).fetchall(),
        "events": db.execute(
            "SELECT * FROM registry_event WHERE study=? ORDER BY seq", (sid,)).fetchall(),
    }


def test_merge_group_three_records_atomic_success():
    """三条记录一次归并：同事务提交，保留项与两条从属版本、历史逐条可追溯。"""
    db, sid, data, why, _ = screened("MERGE3-OK", three_weight_files())
    assert data["pending"] == 3 and len(data["points"]) == 3 and data["history"] == []
    card = pending_cards(data, why)[0]
    assert card["kind"] == "same_name" and len(card["group"]) == 3
    retained, alias1, alias2 = card["group"]
    after = actions.merge_group(db, sid, retained, [alias1, alias2], "DM-三例",
                                "三份文件均为体重 kg，按同一概念归并")
    assert not db.in_transaction
    assert after["pending"] == 1 and len(after["points"]) == 1
    merged = after["points"][retained]
    assert (merged["FIELD"], merged["REVIEW_STATUS"], merged["REVISION"]) == ("体重", "PENDING", 3)
    for alias in (alias1, alias2):
        assert after["provisional"][alias]["REVIEW_STATUS"] == "LINK:" + retained
        assert after["provisional"][alias]["REVISION"] == 2
    assert after["source_ids"] == {retained: retained, alias1: retained, alias2: retained}
    rows = [r for r in after["rows"] if r["FIELD"] == "体重"]
    assert len(rows) == 3 and {r["DP_ID"] for r in rows} == {retained}
    assert {r["SOURCE_DP_ID"] for r in rows} == {retained, alias1, alias2}
    history = [(h["dp"], h["revision"], json.loads(h["current"])["REVIEW_STATUS"])
               for h in after["history"]]
    assert history == [
        (alias1, 2, "LINK:" + retained),
        (retained, 2, "PENDING"),
        (alias2, 2, "LINK:" + retained),
        (retained, 3, "PENDING"),
    ]
    assert all(h["actor"] == "DM-三例" for h in after["history"])
    db.close()


def test_merge_group_three_records_precheck_failure_changes_nothing():
    """三条中第三条单位冲突：整组在写入前失败，数据状态、版本与审核历史均不变。"""
    db, sid, data, why, _ = screened("MERGE3-UNIT", three_weight_files("cm"))
    assert data["pending"] == 3 and len(data["points"]) == 3 and data["history"] == []
    kg = [k for k, p in data["points"].items() if p["UNIT"] == "kg"]
    cm = [k for k, p in data["points"].items() if p["UNIT"] == "cm"]
    assert len(kg) == 2 and len(cm) == 1
    retained, alias_ok, alias_bad = kg[0], kg[1], cm[0]
    before_snapshot = snapshot(db, sid)
    before_raw = raw_state(db, sid)
    with pytest.raises(ValueError, match="类型、选项或单位不同"):
        actions.merge_group(db, sid, retained, [alias_ok, alias_bad], "DM-三例", "尝试三条归并")
    assert not db.in_transaction
    assert raw_state(db, sid) == before_raw
    assert snapshot(db, sid) == before_snapshot
    assert all(p["REVIEW_STATUS"] == "PENDING" and p["REVISION"] == 1
               for p in before_snapshot["points"].values())
    assert before_snapshot["pending"] == 3 and before_snapshot["history"] == []
    db.close()


def test_merge_group_three_records_db_failure_rolls_back_all_writes():
    """写入第二条从属时数据库报错：第一条从属与保留项已写内容一并回滚。"""
    db, sid, data, why, _ = screened("MERGE3-ROLLBACK", three_weight_files())
    retained, alias1, alias2 = pending_cards(data, why)[0]["group"]
    before_snapshot = snapshot(db, sid)
    before_raw = raw_state(db, sid)
    # 注入库级故障：第二条从属的写库中断，前一条从属与保留项的更新已实际执行
    db.execute(
        f"CREATE TRIGGER fail_second_alias BEFORE UPDATE ON data_point "
        f"WHEN NEW.id = '{alias2}' AND NEW.revision = 2 "
        f"BEGIN SELECT RAISE(ABORT,'注入失败：第二条归并写库中断'); END")
    with pytest.raises(sqlite3.IntegrityError, match="注入失败"):
        actions.merge_group(db, sid, retained, [alias1, alias2], "DM-三例", "注入写库失败验证回滚")
    assert not db.in_transaction
    assert raw_state(db, sid) == before_raw
    assert snapshot(db, sid) == before_snapshot
    # 回滚后连接仍可用；移除故障注入后同一归并完整成功
    db.execute("DROP TRIGGER fail_second_alias")
    after = actions.merge_group(db, sid, retained, [alias1, alias2], "DM-三例", "注入写库失败验证回滚")
    assert after["pending"] == 1 and after["points"][retained]["REVISION"] == 3
    assert len(after["history"]) == 4
    assert all(after["provisional"][a]["REVIEW_STATUS"] == "LINK:" + retained
               for a in (alias1, alias2))
    db.close()


# ---------------------------------------------------------------------------
# 02-B / 02-C 界面用户路径（AppTest：独立 SQLite、合成/样例文件）
# ---------------------------------------------------------------------------

def test_ui_uat01_merge_path(ui_env):
    open_ui, open_db = ui_env
    ui = open_ui("UAT-R02-MERGE", uat_files())
    assert metrics(ui) == ["2", "2", "0"]
    assert len(widget(ui, "selectbox", "待审问题").options) == 2
    text = visible_text(ui)
    assert "同名判断：体重" in text and "**疑问**" in text and "**建议**" in text
    assert "kg" in text and "筛选期 · 体重（kg）：___" in text and "体重：___ kg" in text
    assert "DP_" not in text and "/w:document" not in text
    state = snap(open_db)
    assert len(state["history"]) == 2 and all(h["actor"] == ACTOR for h in state["history"])

    # 未明确保留项 / 未填写依据均被阻止
    widget(ui, "button", "确认归并（保留所选）").click().run()
    assert not ui.exception and any("请先明确保留哪一条记录" in e.value for e in ui.error)
    retain = next(o for o in widget(ui, "radio", "保留哪一条（归并后以保留项为准）").options
                  if "A-Matrix.docx" in o)
    widget(ui, "radio", "保留哪一条（归并后以保留项为准）").set_value(retain)
    widget(ui, "button", "确认归并（保留所选）").click().run()
    assert any("请填写审核人和依据" in e.value for e in ui.error)
    widget(ui, "text_input", "归并审核人").set_value("DM-张")
    widget(ui, "text_input", "归并依据").set_value("两处均为体重，单位 kg 一致，按同一概念合并")
    click(ui, "确认归并（保留所选）")

    assert metrics(ui) == ["1", "2", "0"]
    state = snap(open_db)
    assert state["pending"] == 1 and len(state["points"]) == 3 and len(state["rows"]) == 8
    weights = [r for r in state["rows"] if r["FIELD"] == "体重"]
    assert len(weights) == 4
    retained = next(k for k, p in state["points"].items() if p["FIELD"] == "体重")
    assert {r["DP_ID"] for r in weights} == {retained}
    assert sorted(r["SOURCE_FILE"] for r in weights) == ["A-Matrix.docx"] * 3 + ["B-Visit.docx"]
    assert len({r["SOURCE_DP_ID"] for r in weights}) == 2
    assert sum(r["SOURCE_DP_ID"] == retained for r in weights) == 3
    assert state["points"][retained]["REVIEW_STATUS"] == "PENDING"
    assert state["points"][retained]["REVISION"] == 2
    assert len(state["history"]) == 4
    assert {h["revision"] for h in state["history"][-2:]} == {2}
    # 卡片展示合并后的四次采集及来源
    text = visible_text(ui)
    assert "采集次数：4" in text and "A-Matrix.docx、B-Visit.docx" in text
    assert text.count("体重") >= 4 and "DP_" not in text
    # 保留项回到待审，状态为“归并后待审”（未修订定义，不显示“修订待审”）
    assert "归并后待审" in text and "修订待审" not in text
    with closing(open_db()) as db:
        card = pending_cards(*screen(db, 1, uat_files()))[0]
    assert card["status"] == "归并后待审" and card["kind"] == "other"
    assert "归并" in card["question"] and "来源" in card["question"]

    # 确认保留项 -> 0/2/1
    widget(ui, "text_input", "独立确认人").set_value("DM-张")
    widget(ui, "text_input", "独立确认依据").set_value("已核对四次采集与来源，保留项定义可用")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["0", "2", "1"]
    state = snap(open_db)
    assert state["pending"] == 0 and len(state["history"]) == 5
    assert state["points"][retained]["REVIEW_STATUS"] == "REVIEWED"
    assert state["history"][-1]["actor"] == "DM-张"


def test_ui_uat01_independent_path(ui_env):
    open_ui, open_db = ui_env
    ui = open_ui("UAT-R02-INDEP", uat_files())
    assert metrics(ui) == ["2", "2", "0"]
    # 逐条确认：先 A-Matrix 的体重
    choice = next(o for o in widget(ui, "selectbox", "待审问题").options if "A-Matrix.docx" in o)
    widget(ui, "selectbox", "待审问题").set_value(choice).run()
    widget(ui, "text_input", "独立确认人").set_value("DM-李")
    widget(ui, "text_input", "独立确认依据").set_value("A 表为每次访视体重，独立概念")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["1", "2", "1"]
    left = list(widget(ui, "selectbox", "待审问题").options)
    assert len(left) == 1 and "B-Visit.docx" in left[0]
    widget(ui, "text_input", "独立确认人").set_value("DM-李")
    widget(ui, "text_input", "独立确认依据").set_value("B 表体重与 A 表分别保留")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["0", "2", "2"]
    state = snap(open_db)
    assert len(state["points"]) == 4 and state["pending"] == 0
    weights = {k: p for k, p in state["points"].items() if p["FIELD"] == "体重"}
    assert len(weights) == 2 and all(p["REVIEW_STATUS"] == "REVIEWED" for p in weights.values())
    assert all(k == v for k, v in state["source_ids"].items())  # 未归并，来源各自保留
    weight_rows = [r for r in state["rows"] if r["FIELD"] == "体重"]
    assert len(weight_rows) == 4
    assert {r["DP_ID"] for r in weight_rows} == set(weights)
    assert all(r["DP_ID"] == r["SOURCE_DP_ID"] for r in weight_rows)
    assert len(state["candidates"]["体重"]) == 2
    assert len(state["history"]) == 4
    assert [h["actor"] for h in state["history"][2:]] == ["DM-李", "DM-李"]


def test_ui_uat01_defer_path_refresh_twice(ui_env):
    open_ui, open_db = ui_env
    ui = open_ui("UAT-R02-DEFER", uat_files())
    assert metrics(ui) == ["2", "2", "0"]
    before = snap(open_db)
    assert len(before["history"]) == 2
    widget(ui, "text_input", "暂缓操作人").set_value("DM-周")
    widget(ui, "text_input", "暂缓原因").set_value("与统计部确认体重概念后再定")
    click(ui, "暂缓（保持待审）")
    assert metrics(ui) == ["2", "2", "0"]
    after_defer = snap(open_db)
    assert after_defer["pending"] == 2 and len(after_defer["history"]) == 3
    assert "暂缓待审" in visible_text(ui)
    deferred = [p for p in after_defer["points"].values()
                if p["REVIEW_STATUS"] == "PENDING" and p["REVISION"] == 2]
    assert len(deferred) == 1
    assert after_defer["history"][-1]["reason"].startswith("暂缓：")
    # 刷新两次：仍 2/2/0，不新增历史，不自动通过
    for _ in range(2):
        ui.run()
        assert not ui.exception and not ui.error
        assert metrics(ui) == ["2", "2", "0"]
        now = snap(open_db)
        assert now == after_defer and len(now["history"]) == 3


def test_ui_synthetic_cards_hidden_tech_and_revise(ui_env):
    open_ui, open_db = ui_env
    blob = docx("体重 ___", "是否用药 □是 □")
    ui = open_ui("UAT-R02-SYNTH", [("合成-缺单位与缺选项.docx", blob)])
    assert metrics(ui) == ["2", "0", "0"]
    options = list(widget(ui, "selectbox", "待审问题").options)
    assert len(options) == 2
    assert any(o.startswith("单位缺失｜体重") for o in options)
    assert any(o.startswith("选项不明｜是否用药") for o in options)
    text = visible_text(ui)
    assert "DP_" not in text and "/w:document" not in text and "SOURCE_XPATH" not in text
    assert "疑问" in text and "建议" in text and "不会猜测" in text

    # 技术标识开关默认关闭；打开后才可见，关闭后再次隐藏
    widget(ui, "checkbox", "显示技术标识（追溯用）").check().run()
    assert any("DP_" in m.value for m in ui.markdown)
    assert any("/w:document" in (c.value or "") for c in ui.code)
    widget(ui, "checkbox", "显示技术标识（追溯用）").uncheck().run()
    assert "DP_" not in visible_text(ui)
    assert not any("DP_" in m.value for m in ui.markdown)

    # 单位缺失卡：空单位/缺审核人被阻止；人工填写后仍待审
    unit_option = next(o for o in widget(ui, "selectbox", "待审问题").options
                       if o.startswith("单位缺失｜体重"))
    widget(ui, "selectbox", "待审问题").set_value(unit_option).run()
    widget(ui, "text_input", "修订人").set_value("DM-赵")
    widget(ui, "text_input", "修订原因").set_value("对照原件确认单位为 kg")
    widget(ui, "button", "保存修订并继续待审").click().run()
    assert not ui.exception and any("请填写修订后的单位" in e.value for e in ui.error)
    widget(ui, "text_input", "修订后的单位").set_value("kg")
    click(ui, "保存修订并继续待审")
    assert metrics(ui) == ["2", "0", "0"]
    state = snap(open_db)
    weight = next(p for p in state["points"].values() if p["FIELD"] == "体重")
    assert (weight["UNIT"], weight["REVIEW_STATUS"], weight["REVISION"]) == ("kg", "PENDING", 2)
    assert len(state["history"]) == 1
    text = visible_text(ui)
    assert "修订待审" in text and "DP_" not in text
    widget(ui, "text_input", "独立确认人").set_value("DM-赵")
    widget(ui, "text_input", "独立确认依据").set_value("已核对原文与单位 kg")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["1", "0", "1"]

    # 选项不明卡：未选类型/仅一项被阻止；补全后仍待审
    option_card = next(o for o in widget(ui, "selectbox", "待审问题").options
                       if o.startswith("选项不明｜是否用药"))
    widget(ui, "selectbox", "待审问题").set_value(option_card).run()
    widget(ui, "button", "保存修订并继续待审").click().run()
    assert not ui.exception and any("请选择响应类型" in e.value for e in ui.error)
    widget(ui, "selectbox", "响应类型（单选或多选）").set_value("单选")
    widget(ui, "text_input", "修订人").set_value("DM-赵")
    widget(ui, "text_input", "修订原因").set_value("对照原件补全选项")
    widget(ui, "button", "保存修订并继续待审").click().run()
    assert not ui.exception and any("至少填写两个选项" in e.value for e in ui.error)
    widget(ui, "text_area", "修订后的选项（每行一项）").set_value("是\n否")
    click(ui, "保存修订并继续待审")
    assert metrics(ui) == ["1", "0", "1"]
    state = snap(open_db)
    med = next(p for p in state["points"].values() if p["FIELD"] == "是否用药")
    assert (med["RESPONSE_TYPE"], med["RESPONSE_OPTIONS"]) == ("SINGLE", ["是", "否"])
    assert (med["REVIEW_STATUS"], med["REVISION"]) == ("PENDING", 2)
    assert "DP_" not in visible_text(ui)
    widget(ui, "text_input", "独立确认人").set_value("DM-赵")
    widget(ui, "text_input", "独立确认依据").set_value("已核对原文与选项")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["0", "0", "2"]
    state = snap(open_db)
    assert state["pending"] == 0 and len(state["history"]) == 4
    assert not any(q["code"] == "OPTIONS_INCOMPLETE" for q in state["qc"])
    with closing(open_db()) as db:
        data = state | dict(coverage=check_coverage(state, [("合成-缺单位与缺选项.docx", blob)]),
                            standards=standards.profile(db, 1))
        assert freeze.freeze(db, 1, data, "DM-赵", "全部人工确认后冻结") == 1


def test_ui_same_name_conflict_blocks_merge(ui_env):
    open_ui, open_db = ui_env
    files = [("A.docx", docx("体重：___ kg")), ("B.docx", docx("体重：___ cm"))]
    ui = open_ui("UAT-R02-CONFLICT", files)
    assert metrics(ui) == ["2", "0", "0"]
    text = visible_text(ui)
    assert "不能归并" in text and "单位不一致" in text
    assert not any(b.label == "确认归并（保留所选）" for b in ui.button)
    assert "kg" in text and "cm" in text and "DP_" not in text
    state = snap(open_db)
    assert state["pending"] == 2 and len(state["history"]) == 0
    # 冲突时仍可暂缓/独立
    widget(ui, "text_input", "独立确认人").set_value("DM-钱")
    widget(ui, "text_input", "独立确认依据").set_value("单位不同，分别独立")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["1", "0", "1"]


def test_ui_uat01_regression_freeze_unlock_edit_height(ui_env):
    open_ui, open_db = ui_env
    ui = open_ui("UAT-R02-REGRESS", uat_files())
    for _ in range(2):
        widget(ui, "text_input", "独立确认人").set_value("DM-王")
        widget(ui, "text_input", "独立确认依据").set_value("分别确认独立")
        click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["0", "2", "2"]

    def version_form(action, reason):
        widget(ui, "text_input", "版本操作人").set_value("DM-王")
        widget(ui, "text_area", "操作依据及 QC 复核结论").set_value(reason)
        widget(ui, "checkbox", "已对照原件并复核 QC 提示，了解该操作仅适用于采集层").check()
        click(ui, action)

    widget(ui, "checkbox", "查看全部记录、修订或解除归并").check().run()
    version_form("冻结当前版本", "已核对原件、QC 与全部数据点")
    with closing(open_db()) as db:
        assert freeze.locked(db, 1) and freeze.versions(db, 1) == [1]
        first = freeze.read(db, 1, 1)
    version_form("解锁并保留历史", "需按原件修订身高字段名")
    with closing(open_db()) as db:
        assert not freeze.locked(db, 1)

    widget(ui, "checkbox", "查看全部记录、修订或解除归并").check().run()
    selector = widget(ui, "selectbox", "选择数据点")
    selector.set_value(next(o for o in selector.options if "身高" in o)).run()
    widget(ui, "text_input", "字段").set_value("身高值")
    widget(ui, "text_input", "修订人").set_value("DM-王")
    widget(ui, "text_input", "修改原因").set_value("按原件修订字段名")
    click(ui, "保存并重新待审")
    assert metrics(ui) == ["1", "1", "2"]
    state = snap(open_db)
    edited = next(p for p in state["points"].values() if p["FIELD"] == "身高值")
    assert (edited["REVIEW_STATUS"], edited["REVISION"]) == ("PENDING", 3)
    assert state["points"][edited["DP_ID"]]["UNIT"] == "cm"
    assert all(r["SOURCE_FIELD"] == "身高" for r in state["rows"]
               if r["DP_ID"] == edited["DP_ID"])

    # 修订后必须重新人工确认，不再自动通过
    widget(ui, "checkbox", "查看全部记录、修订或解除归并").uncheck().run()
    text = visible_text(ui)
    assert "待确认：身高值" in text and "修订待审" in text and "DP_" not in text
    widget(ui, "text_input", "独立确认人").set_value("DM-王")
    widget(ui, "text_input", "独立确认依据").set_value("已核对修订后的身高值")
    click(ui, "确认当前点独立并复核")
    assert metrics(ui) == ["0", "1", "3"]
    state = snap(open_db)
    assert state["pending"] == 0 and len(state["history"]) == 6
    assert state["history"][-1]["actor"] == "DM-王"

    # 重新冻结为 V2，V1 快照保持不变
    widget(ui, "checkbox", "查看全部记录、修订或解除归并").check().run()
    version_form("冻结当前版本", "修订后重新核对并冻结")
    with closing(open_db()) as db:
        assert freeze.versions(db, 1) == [1, 2]
        assert freeze.read(db, 1, 1) == first
        second = freeze.read(db, 1, 2)
        assert any(p["FIELD"] == "身高值" for p in second["points"].values())
        assert any(p["FIELD"] == "身高" for p in first["points"].values())
