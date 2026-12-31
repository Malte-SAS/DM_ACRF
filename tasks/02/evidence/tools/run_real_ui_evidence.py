"""Room 02 真实浏览器 UAT 证据脚本（本文件是工作区 _tools/room2_evidence.py 的存档副本）。

运行前提：Streamlit 应用已在本机 8512 端口运行（见 HANDOFF.md 的启动命令），
Chrome headless 已以 --remote-debugging-port=9223 启动，venv 内有 websockets。

每个场景使用独立的新研究号；只上传合成/公开样例文件（UAT-01 与 synthetic/）。
每一步会：等待界面空闲 -> 校验指标 -> 截图 -> 从真实应用数据库导出状态 JSON。
用法（工作区根目录）：
    python tasks/02/evidence/tools/run_real_ui_evidence.py
"""
import json
import shutil
import sqlite3
import sys
import time
import traceback
from collections import Counter
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOM = HERE.parents[3]      # room2/ 根目录
WS = HERE.parents[4]        # 工作区根目录
sys.path.insert(0, str(HERE))   # 同目录的 cdp_driver.py
sys.path.insert(0, str(ROOM))
sys.path.insert(0, str(ROOM / "clinical-crf-to-cdisc"))

from cdp_driver import CDP  # noqa: E402
from crf import freeze, storage  # noqa: E402
from crf.auto_review import ACTOR, queue, screen  # noqa: E402
from crf.workflow import snapshot  # noqa: E402
from ui.questions import pending_cards  # noqa: E402

URL = "http://127.0.0.1:8512"
DB = ROOM / "study-review.sqlite"
EV = ROOM / "tasks" / "02" / "evidence"
SHOTS = EV / "screenshots"
STATE = EV / "state"
LOGS = EV / "logs"
UAT = ROOM / "UAT-01"
SYN = EV / "synthetic"
FILES_UAT = [UAT / "A-Matrix.docx", UAT / "B-Visit.docx"]

LOG_LINES = []
STEPS = []
C = None


def emit(line=""):
    print(line, flush=True)
    LOG_LINES.append(line)


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    emit(f"  [OK] {msg}")


def sid_of(study):
    raw = sqlite3.connect(str(DB))
    try:
        row = raw.execute("SELECT id FROM study WHERE name=? ORDER BY id DESC LIMIT 1",
                          (study,)).fetchone()
    finally:
        raw.close()
    return row[0] if row else None


def hist_brief(h):
    brief = {k: h[k] for k in ("dp", "revision", "actor", "reason", "created") if k in h}
    current = h.get("current")
    if isinstance(current, str):
        try:
            current = json.loads(current)
        except Exception:
            current = None
    if isinstance(current, dict):
        brief["current"] = {k: current.get(k) for k in (
            "FIELD", "UNIT", "RESPONSE_TYPE", "RESPONSE_OPTIONS", "REVIEW_STATUS", "REVISION")}
    return brief


def build_state(study, files, metrics, note=""):
    sid = sid_of(study)
    pairs = [(p.name, p.read_bytes()) for p in files]
    with closing(storage.connect(str(DB))) as db:
        snap = snapshot(db, sid)
        data, why = screen(db, sid, pairs)
        summary = queue(data, why)
        cards = pending_cards(data, why)
        counts = Counter(x["状态"] for x in summary)
        versions = freeze.versions(db, sid)
        versions_detail = {}
        for v in versions:
            rel = freeze.read(db, sid, v)
            versions_detail[str(v)] = {
                "pending": rel["pending"],
                "points": sorted(p["FIELD"] for p in rel["points"].values()),
                "height_fields": sorted(p["FIELD"] for p in rel["points"].values()
                                        if "身高" in p["FIELD"]),
                "review_status": {p["FIELD"]: p["REVIEW_STATUS"] for p in rel["points"].values()},
            }
        state = {
            "study": study,
            "sid": sid,
            "ui_metrics": ({"需人工": metrics[0], "规则通过": metrics[1], "人工已审": metrics[2]}
                           if metrics else None),
            "ui_view": "frozen" if not metrics else "exceptions",
            "queue_counts": {"需人工": counts.get("需人工", 0), "规则通过": counts.get("规则通过", 0),
                             "人工已审": counts.get("人工已审", 0)},
            "pending": snap["pending"],
            "summary": summary,
            "cards": [{
                "dp_id": c["dp_id"], "kind": c["kind"], "kind_label": c["kind_label"],
                "field": c["field"], "label": c["label"], "status": c["status"],
                "question": c["question"], "suggestion": c["suggestion"],
                "actions": c["actions"], "action_labels": c["action_labels"],
                "conflicts": c["conflicts"], "merge_blocked": c["merge_blocked"],
                "merge_block_reason": c["merge_block_reason"],
                "sides": [{"dp_id": s["dp_id"], "file_label": s["file_label"],
                           "unit_label": s["unit_label"], "visit_label": s["visit_label"],
                           "occurrence_count": s["occurrence_count"], "status": s["status"],
                           "originals": [o["original"] for o in s["occurrences"]]}
                          for s in c["sides"]],
            } for c in cards],
            "history_count": len(snap["history"]),
            "history": [hist_brief(h) for h in snap["history"]],
            "points": [{
                "DP_ID": p["DP_ID"], "FIELD": p["FIELD"], "UNIT": p["UNIT"],
                "RESPONSE_TYPE": p["RESPONSE_TYPE"], "RESPONSE_OPTIONS": p["RESPONSE_OPTIONS"],
                "REVIEW_STATUS": p["REVIEW_STATUS"], "REVISION": p["REVISION"],
            } for p in snap["points"].values()],
            "rows": snap["rows"],
            "source_ids": snap["source_ids"],
            "candidates": snap["candidates"],
            "qc": snap["qc"],
            "freeze": {
                "locked": freeze.locked(db, sid),
                "versions": versions,
                "events": freeze.events(db, sid),
                "snapshots": versions_detail,
            },
            "note": note,
        }
    return state


def step(c, scenario, slug, study, files, expected=None, note=""):
    """Verify UI metrics against the database, take a screenshot and dump state JSON."""
    metrics = c.metrics()
    if expected is not None and metrics != list(expected):
        c.wait_metrics(expected)
        metrics = c.metrics()
    emit(f"\n[{scenario}] {slug} | study={study} | UI 需人工/规则通过/人工已审={metrics or '（冻结视图不显示指标行）'}")
    state = build_state(study, files, metrics, note)
    counts = state["queue_counts"]
    if metrics:
        ui_counts = [int(x) for x in metrics]
        check(ui_counts == [counts["需人工"], counts["规则通过"], counts["人工已审"]],
              f"UI 指标 {ui_counts} 与数据库队列统计 {counts} 一致")
        check(state["pending"] == ui_counts[0],
              f"snapshot.pending={state['pending']} == 需人工 {ui_counts[0]}")
        if expected is not None:
            check(metrics == list(expected), f"预期指标 {list(expected)} 实测 {metrics}")
    else:
        check(expected is None, f"冻结视图不显示指标行；数据库队列统计 {counts}")
    shot = SHOTS / f"{slug}.png"
    w, h = c.screenshot(shot)
    emit(f"  screenshot: {shot.name} ({w}x{h})")
    json_path = STATE / f"{slug}.json"
    json_path.write_text(json.dumps(state, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    emit(f"  state: {json_path.name} | pending={state['pending']} points={len(state['points'])} "
         f"rows={len(state['rows'])} history={state['history_count']} "
         f"versions={state['freeze']['versions']} locked={state['freeze']['locked']}")
    if note:
        emit(f"  note: {note}")
    STEPS.append({
        "scenario": scenario, "step": slug, "study": study,
        "需人工": counts["需人工"], "规则通过": counts["规则通过"], "人工已审": counts["人工已审"],
        "ui_metrics": metrics or None,
        "pending": state["pending"], "points": len(state["points"]), "rows": len(state["rows"]),
        "history": state["history_count"], "versions": state["freeze"]["versions"],
        "locked": state["freeze"]["locked"], "note": note,
        "evidence": f"`screenshots/{slug}.png`；`state/{slug}.json`",
    })
    return state


def open_study(c, study, files):
    c.navigate(URL)
    c.wait("!!document.querySelector('input[aria-label=\"研究编号\"]')", timeout=45)
    c.wait_idle(first=0.6)
    c.set_text("研究编号", study)
    c.wait_idle(first=0.6)
    c.upload(files)
    for f in files:
        c.wait_text(f.name, timeout=40)
    c.wait_idle(first=0.6)
    c.press_button("导入并筛选例外", first=0.9)
    c.wait_text("仅复核例外。", timeout=60)
    c.wait_idle(first=0.5)


def fill(c, pairs):
    for label, value in pairs:
        c.set_text(label, value)


def body(c):
    return c.text()


def expanders(c):
    """Expander 标题列表（用于判断“技术标识（追溯用）”区是否渲染；复选框标签同名不算）。"""
    return json.loads(c.js(
        "JSON.stringify([...document.querySelectorAll('[data-testid=\"stExpander\"] summary')]"
        ".map(e => e.innerText.replace(/\\s+/g, ' ').trim()))"))


def _textarea_or_input_exists(c, label):
    return bool(c.js(
        "!![...document.querySelectorAll('input,textarea')].find("
        f"e => e.getAttribute('aria-label') === {json.dumps(label, ensure_ascii=False)})"))


# ---------------------------------------------------------------------------
def scenario_merge(c):
    scenario = "S1 合并路径"
    study = "UAT-R02-MERGE"
    emit(f"\n==================== {scenario} / {study} ====================")
    open_study(c, study, FILES_UAT)
    state = step(c, scenario, "01-init-same-name", study, FILES_UAT, ["2", "2", "0"],
                 "初始：仅两条体重同名待审，身高与测量日期规则通过，历史仅两条规则记录")
    t = body(c)
    check("同名判断：体重" in t, "卡片标题为 同名判断：体重")
    check("疑问：" in t and "建议：" in t, "卡片同时展示疑问与建议")
    check("A-Matrix.docx" in t and "B-Visit.docx" in t, "并排展示两侧文件")
    check("单位：kg" in t and "筛选期 · 体重（kg）：___" in t and "体重：___ kg" in t,
          "并排展示两侧单位与原文（含筛选期/基线期/治疗结束）")
    check("DP_" not in t and "/w:document" not in t, "默认隐藏技术标识（无 DP_、无 xpath）")
    check(len(state["cards"]) == 2 and all(x["kind"] == "same_name" for x in state["cards"]),
          "待审问题下拉恰有 2 张同名判断卡片")
    check(state["history_count"] == 2 and all(h["actor"] == ACTOR for h in state["history"]),
          "历史 2 条，操作人均为 SYSTEM:CRF_RULES_V1")
    check(state["candidates"] == {"体重": sorted(state["candidates"]["体重"])}
          and len(state["candidates"]["体重"]) == 2, "候选仅体重，2 个候选点")

    # 未选保留项 -> 阻止
    c.press_button("确认归并（保留所选）")
    check("请先明确保留哪一条记录" in body(c), "未选保留项时提示：请先明确保留哪一条记录")
    step(c, scenario, "02a-merge-retain-required", study, FILES_UAT, ["2", "2", "0"],
         "阻止：未明确保留项，未产生任何变更")

    # 选保留项但未填审核人/依据 -> 阻止（明确保留 A-Matrix 这一条，按其 3 次访视采集为准）
    c.radio("A-Matrix.docx")
    c.press_button("确认归并（保留所选）")
    check("请填写审核人和依据，二者均不得为空" in body(c),
          "未填审核人/依据时提示：请填写审核人和依据，二者均不得为空")
    step(c, scenario, "02b-merge-actor-required", study, FILES_UAT, ["2", "2", "0"],
         "阻止：未填归并审核人与依据，未产生任何变更")

    # 明确保留项 A-Matrix 并填写依据 -> 合并
    fill(c, [("归并审核人", "DM-张"), ("归并依据", "两处均为体重，单位 kg 一致，按同一概念合并")])
    c.press_button("确认归并（保留所选）")
    c.wait_metrics(["1", "2", "0"])
    state = step(c, scenario, "03-merged-retained-pending", study, FILES_UAT, ["1", "2", "0"],
                 "合并后 1/2/0：保留项 A-Matrix 回到待审，B 归并为从属来源；核对四次采集及来源")
    t = body(c)
    check("采集次数：4" in t, "卡片显示合并后 4 次采集")
    check("A-Matrix.docx、B-Visit.docx" in t, "卡片来源显示两份文件")
    for orig in ("筛选期 · 体重（kg）：___", "基线期 · 体重（kg）：（空白）",
                 "治疗结束 · 体重（kg）：___", "体重：___ kg"):
        check(orig in t, f"卡片展示原文：{orig}")
    check("DP_" not in t, "合并后卡片仍隐藏技术标识")
    weights = [r for r in state["rows"] if r["FIELD"] == "体重"]
    check(len(weights) == 4, "数据库体重采集 4 条")
    check(len({r["SOURCE_DP_ID"] for r in weights}) == 2, "4 次采集来自 2 个原始来源数据点")
    check(sorted(r["SOURCE_FILE"] for r in weights)
          == ["A-Matrix.docx"] * 3 + ["B-Visit.docx"], "来源文件为 A×3 + B×1")
    check(len(state["points"]) == 3 and state["rows"] and len(state["rows"]) == 8,
          "逻辑点 3 个、采集 8 行")
    retained = next(p for p in state["points"]
                    if p["FIELD"] == "体重" and p["REVIEW_STATUS"] == "PENDING")
    check(retained["REVIEW_STATUS"] == "PENDING" and retained["REVISION"] == 2,
          "保留项 A-Matrix 状态 PENDING、REVISION=2")
    check(state["cards"][0]["dp_id"] == retained["DP_ID"], "待审卡片为保留项 A-Matrix")
    check(any("A-Matrix.docx" in s["file_label"] and s["occurrence_count"] == 4
              for s in state["cards"][0]["sides"]),
          "保留项归于 A-Matrix 且采集次数为 4")
    moved = {k: v for k, v in state["source_ids"].items() if k != v}
    check(len(moved) == 1, "来源映射：恰有 1 个来源被归并到保留项")
    check(len(state["history"]) == 4, "历史 4 条（2 条规则 + 2 条归并记录）")
    check({h["revision"] for h in state["history"][-2:]} == {2}, "两条归并历史均为 REVISION=2")
    check({h["dp"] for h in state["history"][-2:]} == {retained["DP_ID"], next(iter(moved))},
          "归并历史分别记录保留项与被归并来源")
    check(state["history"][-1]["actor"] == "DM-张", "历史操作人为归并审核人 DM-张")
    check("归并后待审" in t and "修订待审" not in t, "合并后卡片状态为 归并后待审（保留项回到待审，非人工修订）")
    check(state["cards"][0]["status"] == "归并后待审", "卡片数据状态为 归并后待审")
    check("归并" in state["cards"][0]["question"] and "来源" in state["cards"][0]["question"],
          "卡片疑问提示核对保留项的全部采集与来源")

    # 确认保留项
    fill(c, [("独立确认人", "DM-张"), ("独立确认依据", "已核对四次采集与来源，保留项定义可用")])
    c.press_button("确认当前点独立并复核")
    c.wait_metrics(["0", "2", "1"])
    state = step(c, scenario, "04-merge-confirmed", study, FILES_UAT, ["0", "2", "1"],
                 "确认保留项后 0/2/1：归并后的体重点已人工复核")
    retained = next(p for p in state["points"]
                    if p["FIELD"] == "体重" and p["REVIEW_STATUS"] == "REVIEWED")
    check(retained["REVIEW_STATUS"] == "REVIEWED" and state["pending"] == 0,
          "保留项 REVIEWED、pending=0")
    check(state["history_count"] == 5 and state["history"][-1]["actor"] == "DM-张",
          "历史 5 条，最后一条为人工确认")
    return state


def scenario_independent(c):
    scenario = "S2 独立路径"
    study = "UAT-R02-INDEP"
    emit(f"\n==================== {scenario} / {study} ====================")
    open_study(c, study, FILES_UAT)
    state = step(c, scenario, "05a-indep-before", study, FILES_UAT, ["2", "2", "0"],
                 "独立路径起点：2/2/0")
    check(len(state["cards"]) == 2, "初始 2 张待审问题")

    fill(c, [("独立确认人", "DM-李"), ("独立确认依据", "B 表体重与 A 表为不同概念，B 表单独保留")])
    c.press_button("确认当前点独立并复核")
    c.wait_metrics(["1", "2", "1"])
    state = step(c, scenario, "05b-indep-first-confirmed", study, FILES_UAT, ["1", "2", "1"],
                 "逐条确认第一条后 1/2/1，剩余 1 张卡片仍待审")
    check(len(state["cards"]) == 1, "剩余待审卡片恰有 1 张")
    check(state["cards"][0]["status"] == "待审", "剩余卡片仍为待审（未联动通过）")
    check("A-Matrix.docx" in state["cards"][0]["label"]
          or "B-Visit.docx" in state["cards"][0]["label"], "剩余卡片为另一条同名体重")

    fill(c, [("独立确认人", "DM-李"), ("独立确认依据", "A 表为每次访视体重，独立概念，与 B 表分别保留")])
    c.press_button("确认当前点独立并复核")
    c.wait_metrics(["0", "2", "2"])
    state = step(c, scenario, "06-indep-both-confirmed", study, FILES_UAT, ["0", "2", "2"],
                 "两条分别确认独立后 0/2/2：两个体重概念及来源分别保留")
    weights = [p for p in state["points"] if p["FIELD"] == "体重"]
    check(len(weights) == 2 and all(p["REVIEW_STATUS"] == "REVIEWED" for p in weights),
          "两个体重概念均为 REVIEWED")
    check(len(state["points"]) == 4 and len(state["rows"]) == 8, "逻辑点 4 个、采集 8 行")
    check(all(k == v for k, v in state["source_ids"].items()), "来源映射恒等：未归并，来源各自保留")
    rows = [r for r in state["rows"] if r["FIELD"] == "体重"]
    check(len(rows) == 4 and all(r["DP_ID"] == r["SOURCE_DP_ID"] for r in rows),
          "4 条体重采集的 DP_ID 与 SOURCE_DP_ID 一致（未合并）")
    check(len({r["DP_ID"] for r in rows}) == 2, "体重采集分属 2 个独立数据点")
    check(state["history_count"] == 4 and [h["actor"] for h in state["history"][2:]] == ["DM-李", "DM-李"],
          "历史 4 条：2 条规则 + 2 条人工独立确认")
    return state


def scenario_defer(c):
    scenario = "S3 暂缓路径"
    study = "UAT-R02-DEFER"
    emit(f"\n==================== {scenario} / {study} ====================")
    open_study(c, study, FILES_UAT)
    step(c, scenario, "07a-defer-before", study, FILES_UAT, ["2", "2", "0"], "暂缓前 2/2/0，历史 2 条")
    fill(c, [("暂缓操作人", "DM-周"), ("暂缓原因", "与统计部确认体重概念后再定")])
    c.press_button("暂缓（保持待审）")
    c.wait_metrics(["2", "2", "0"])
    c.wait_text("暂缓待审")
    state = step(c, scenario, "07b-defer-still-pending", study, FILES_UAT, ["2", "2", "0"],
                 "暂缓后仍 2/2/0：不计入已审，历史 +1 且原因为 暂缓：…")
    deferred = [p for p in state["points"] if p["REVIEW_STATUS"] == "PENDING" and p["REVISION"] == 2]
    check(len(deferred) == 1 and deferred[0]["FIELD"] == "体重", "1 个体重点 REVISION=2 且仍 PENDING")
    check(state["history_count"] == 3 and state["history"][-1]["reason"].startswith("暂缓：")
          and state["history"][-1]["actor"] == "DM-周", "历史 3 条，末条为 暂缓：…（DM-周）")
    check(state["cards"][0]["status"] == "暂缓待审", "被暂缓卡片状态显示 暂缓待审")

    for index in (1, 2):
        open_study(c, study, FILES_UAT)   # 真实刷新：整页重载后重新导入同一研究号与同一批文件
        c.wait_text("暂缓待审", timeout=45)
        state = step(c, scenario, f"0{7 + index}-refresh{index}-still", study, FILES_UAT,
                     ["2", "2", "0"], f"刷新第 {index} 次（整页重载+重新导入）后仍 2/2/0，历史不新增")
        deferred = [p for p in state["points"]
                    if p["REVIEW_STATUS"] == "PENDING" and p["REVISION"] == 2]
        check(len(deferred) == 1 and deferred[0]["UNIT"] == "kg", "暂缓点未自动通过、未被改写")
        check(state["history_count"] == 3 and state["history"][-1]["reason"].startswith("暂缓："),
              "历史仍为 3 条，未新增")
        check(state["cards"][0]["status"] == "暂缓待审", "刷新后卡片状态仍为 暂缓待审")
    return state


def scenario_synth(c):
    scenario = "S4 合成例（缺单位/选项不明）"
    study = "UAT-R02-SYNTH"
    f = [SYN / "合成-缺单位与缺选项.docx"]
    emit(f"\n==================== {scenario} / {study} ====================")
    open_study(c, study, f)
    chosen = c.select("待审问题", "单位缺失｜体重")
    c.wait_idle()
    emit(f"  选择待审问题 -> {chosen}")
    c.wait_text("单位缺失：体重", timeout=30)
    state = step(c, scenario, "10-synth-default-hidden-tech", study, f, ["2", "0", "0"],
                 "合成输入「体重 ___」「是否用药 □是 □」：初始 2/0/0，默认隐藏技术标识")
    t = body(c)
    check("单位缺失：体重" in t and "单位" in t and "不会猜测" in t, "体重卡提示核对/填写单位且不猜填")
    check("体重 ___" in t, "体重卡展示原文 体重 ___")
    check("修订后的单位" in t and "修订后的选项" not in t, "当前卡片提供人工填写单位的修订输入")
    check("DP_" not in t and "SOURCE_XPATH" not in t and "/w:document" not in t,
          "默认不出现 DP_、SOURCE_XPATH、xpath 路径")
    titles = expanders(c)
    emit(f"  当前展开区标题={titles}")
    check(not any("技术标识" in x for x in titles), "默认不渲染技术标识（追溯用）区")
    kinds = {x["kind"] for x in state["cards"]}
    check(kinds == {"missing_unit", "missing_options"}, "数据库待审卡恰为单位缺失与选项不明两类")
    by_kind = {x["kind"]: x for x in state["cards"]}
    check(any(x["kind"] == "missing_options" and "是否用药" in x["label"] for x in state["cards"]),
          "另一张卡片为 选项不明｜是否用药（标签含 选项不明｜是否用药）")
    check(by_kind["missing_unit"]["field"] == "体重", "单位缺失卡字段为 体重")
    check([x["actions"] for x in state["cards"]] == [["revise", "defer"], ["revise", "defer"]],
          "两类卡片动作均为 修订/暂缓（无归并、无独立确认）")
    options = [x["label"] for x in state["cards"]]
    check(all("DP_" not in x for x in options), "卡片标签使用业务语言，不含技术标识")

    # 打开技术标识开关
    c.checkbox("显示技术标识（追溯用）", True)
    c.wait_idle()
    c.wait("[...document.querySelectorAll('[data-testid=\"stExpander\"]')].some("
           "e => ((e.querySelector('summary') || {innerText: ''}).innerText || '').includes('技术标识'))",
           timeout=30)
    check(any("技术标识" in x for x in expanders(c)), "勾选后渲染 技术标识（追溯用） 展开区")
    c.expander("技术标识（追溯用）", True)
    time.sleep(0.5)
    t = body(c)
    check("DP_ID：DP_" in t and "SOURCE_XPATH：" in t, "勾选并展开后可见 DP_ID 与 SOURCE_XPATH")
    step(c, scenario, "11-synth-show-tech", study, f, ["2", "0", "0"],
         "勾选 显示技术标识（追溯用） 并展开后，可追溯 DP_ID/SOURCE_XPATH；业务区不变")
    c.expander("技术标识（追溯用）", False)
    c.checkbox("显示技术标识（追溯用）", False)
    c.wait_idle()
    check("DP_" not in body(c) and not any("技术标识" in x for x in expanders(c)),
          "关闭开关后技术标识再次隐藏（不渲染技术标识区）")

    # 单位缺失：未填单位被阻止
    check("单位缺失：体重" in body(c), "当前卡片为单位缺失：体重")
    fill(c, [("修订人", "DM-赵"), ("修订原因", "对照原件确认单位为 kg")])
    c.press_button("保存修订并继续待审")
    check("请填写修订后的单位，系统不会代为猜测" in body(c),
          "未填单位时提示：请填写修订后的单位，系统不会代为猜测")
    step(c, scenario, "12-missing-unit-blocked", study, f, ["2", "0", "0"],
         "阻止：未填单位直接保存，提示由人工填写且系统不猜填；点位未变")
    state = _load_state("12-missing-unit-blocked")
    weight = next(p for p in state["points"] if p["FIELD"] == "体重")
    check(weight["UNIT"] == "" and weight["REVISION"] == 1 and state["history_count"] == 0,
          "草案未写入：体重 UNIT 仍为空、REVISION=1、历史仍 0 条")

    # 人工填写 kg -> 仍待审
    fill(c, [("修订后的单位", "kg")])
    c.press_button("保存修订并继续待审")
    c.wait_metrics(["2", "0", "0"])
    c.wait_text("修订待审")
    state = step(c, scenario, "13-unit-revised-pending", study, f, ["2", "0", "0"],
                 "人工填写单位 kg 后 2/0/0：体重变为 修订待审，未自动通过")
    weight = next(p for p in state["points"] if p["FIELD"] == "体重")
    check((weight["UNIT"], weight["REVIEW_STATUS"], weight["REVISION"]) == ("kg", "PENDING", 2),
          "体重 UNIT=kg、REVIEW_STATUS=PENDING、REVISION=2")
    check(state["history_count"] == 1 and state["history"][-1]["actor"] == "DM-赵",
          "历史 1 条（人工修订），操作人 DM-赵")
    weight_card = next(x for x in state["cards"] if x["field"] == "体重")
    check(weight_card["status"] == "修订待审" and "independent" in weight_card["actions"],
          "修订后体重卡片状态 修订待审，可继续确认独立或再修订/暂缓")
    check("DP_" not in body(c), "修订后卡片仍隐藏技术标识")

    # 确认体重
    fill(c, [("独立确认人", "DM-赵"), ("独立确认依据", "已核对原文与单位 kg")])
    c.press_button("确认当前点独立并复核")
    c.wait_metrics(["1", "0", "1"])
    state = step(c, scenario, "14-synth-weight-confirmed", study, f, ["1", "0", "1"],
                 "确认修订后的体重点后 1/0/1；剩余 1 张选项不明卡片")
    check(len(state["cards"]) == 1 and state["cards"][0]["kind"] == "missing_options",
          "剩余卡片为 选项不明：是否用药")

    # 选项不明：选卡
    chosen = c.select("待审问题", "选项不明｜是否用药")
    c.wait_idle()
    emit(f"  选择待审问题 -> {chosen}")
    c.wait_text("修订后的选项（每行一项）", timeout=30)
    options_text = c.js("""(() => {const t=[...document.querySelectorAll('textarea')].find(e=>e.getAttribute('aria-label')==='修订后的选项（每行一项）'); return t ? t.value : null;})()""")
    emit(f"  选项文本域默认值={options_text!r}（仅含已识别到的选项，系统不猜填缺失项）")
    check(options_text == "是", "选项文本域未预填缺失选项（默认仅含已识别的 1 项 是）")

    # 未选响应类型被阻止
    fill(c, [("修订人", "DM-赵"), ("修订原因", "对照原件补全选项")])
    c.press_button("保存修订并继续待审")
    check("请选择响应类型（单选或多选）" in body(c), "未选响应类型时提示：请选择响应类型（单选或多选）")
    step(c, scenario, "15-missing-options-type-required", study, f, ["1", "0", "1"],
         "阻止：未选响应类型直接保存，提示先选择单选或多选；点位未变")

    # 选单选、仅一项选项 -> 阻止
    c.select("响应类型（单选或多选）", "单选")
    c.wait_idle(first=0.4)
    c.press_button("保存修订并继续待审")
    check("至少填写两个选项" in body(c), "仅 1 个选项时提示：至少填写两个选项")
    step(c, scenario, "16-missing-options-one-option-blocked", study, f, ["1", "0", "1"],
         "阻止：响应类型=单选但仅 1 个选项，提示至少填写两个选项；点位未变")
    state = _load_state("16-missing-options-one-option-blocked")
    med = next(p for p in state["points"] if p["FIELD"] == "是否用药")
    check((med["RESPONSE_TYPE"], med["RESPONSE_OPTIONS"], med["REVISION"]) == ("MULTIPLE", ["是", ""], 1),
          "草案未写入：是否用药仍 MULTIPLE/[是, 空]/REVISION=1")

    # 补全选项 -> 仍待审
    c.set_textarea("修订后的选项（每行一项）", "是\n否")
    c.press_button("保存修订并继续待审")
    c.wait_metrics(["1", "0", "1"])
    c.wait_text("修订待审")
    state = step(c, scenario, "17-options-revised-pending", study, f, ["1", "0", "1"],
                 "人工补全 是/否 并选 单选 后 1/0/1：是否用药 修订待审，未自动通过")
    med = next(p for p in state["points"] if p["FIELD"] == "是否用药")
    check((med["RESPONSE_TYPE"], med["RESPONSE_OPTIONS"]) == ("SINGLE", ["是", "否"]),
          "是否用药 RESPONSE_TYPE=SINGLE、RESPONSE_OPTIONS=[是, 否]")
    check((med["REVIEW_STATUS"], med["REVISION"]) == ("PENDING", 2),
          "是否用药 PENDING、REVISION=2")
    check(not any(q["code"] == "OPTIONS_INCOMPLETE" for q in state["qc"]),
          "补全后 QC 不再有 OPTIONS_INCOMPLETE")
    check("DP_" not in body(c), "修订后卡片仍隐藏技术标识")

    fill(c, [("独立确认人", "DM-赵"), ("独立确认依据", "已核对原文与选项")])
    c.press_button("确认当前点独立并复核")
    c.wait_metrics(["0", "0", "2"])
    state = step(c, scenario, "18-synth-all-confirmed", study, f, ["0", "0", "2"],
                 "两张合成问题卡修订并确认后 0/0/2，pending=0")
    check(state["pending"] == 0 and state["history_count"] == 4, "pending=0、历史 4 条")
    return state


def _load_state(slug):
    return json.loads((STATE / f"{slug}.json").read_text(encoding="utf-8"))


def scenario_conflict(c, scenario, study, slug, files, expected_reason, label):
    emit(f"\n==================== {scenario} / {study} ====================")
    open_study(c, study, files)
    t = body(c)
    check("不能归并" in t, "卡片明确显示 不能归并")
    check(expected_reason in t, f"说明冲突原因：{expected_reason}")
    buttons = [b for b in c.buttons() if b.strip()]
    check(not any("确认归并" in b for b in buttons), "不提供 确认归并 按钮")
    check("确认当前点独立并复核" in buttons and "暂缓（保持待审）" in buttons,
          "仍提供 独立确认 与 暂缓 动作")
    state = step(c, scenario, slug, study, files, ["2", "0", "0"],
                 f"同名冲突（{label}）说明原因并阻止归并；仍可独立确认或暂缓")
    check(len(state["cards"]) == 2 and all(x["merge_blocked"] for x in state["cards"]),
          "两张卡片均标记 merge_blocked")
    check(all("merge" not in x["actions"] for x in state["cards"]), "动作列表不含 merge")
    check(expected_reason in state["cards"][0]["merge_block_reason"], "卡片数据含冲突原因")
    check(state["pending"] == 2 and state["history_count"] == 0, "无变更：pending=2、历史 0 条")
    check(all(p["REVIEW_STATUS"] == "PENDING" for p in state["points"]), "所有点仍为 PENDING")
    return state


def scenario_regress(c):
    scenario = "S6 回归（冻结/解锁/身高修订）"
    study = "UAT-R02-REGRESS"
    emit(f"\n==================== {scenario} / {study} ====================")
    open_study(c, study, FILES_UAT)
    for i in range(2):
        fill(c, [("独立确认人", "DM-王"), ("独立确认依据", "分别确认独立")])
        c.press_button("确认当前点独立并复核")
        c.wait_metrics(["1" if i == 0 else "0", "2", "1" if i == 0 else "2"])
    state = step(c, scenario, "22-regress-both-independent", study, FILES_UAT, ["0", "2", "2"],
                 "回归前置：两条体重分别独立确认后 0/2/2，可冻结")
    check(state["pending"] == 0 and state["history_count"] == 4, "pending=0、历史 4 条")

    c.checkbox("查看全部记录、修订或解除归并", True)
    c.wait_idle()
    c.wait_text("采集场景", timeout=40)
    c.wait_text("同名候选与人工复核", timeout=20)
    step(c, scenario, "23-regress-all-points", study, FILES_UAT, ["0", "2", "2"],
         "查看全部记录视图：展示采集场景与版本记录表单")

    def version_form(action, reason):
        fill(c, [("版本操作人", "DM-王")])
        c.set_textarea("操作依据及 QC 复核结论", reason)
        c.checkbox("已对照原件并复核 QC 提示，了解该操作仅适用于采集层", True)
        c.press_button(action, first=1.0)

    version_form("冻结当前版本", "已核对原件、QC 与全部数据点")
    c.wait_text("当前批次已冻结", timeout=45)
    c.wait_idle()
    state = step(c, scenario, "24-regress-frozen-v1", study, FILES_UAT, None,
                 "冻结 V1：界面提示 当前批次已冻结（冻结视图不显示指标行），批次只读；数据库队列 0/2/2")
    fz = state["freeze"]
    check(fz["locked"] and fz["versions"] == [1], "数据库 locked=True、versions=[1]")
    check(fz["snapshots"]["1"]["pending"] == 0 and "身高" in fz["snapshots"]["1"]["height_fields"],
          "V1 快照 pending=0 且字段为 身高")
    check([e["action"] for e in fz["events"]] == ["FREEZE"] and fz["events"][0]["actor"] == "DM-王",
          "版本事件 1 条 FREEZE（DM-王）")
    check([b for b in c.buttons() if b.strip() and "解锁并保留历史" in b], "冻结视图提供 解锁并保留历史 按钮")

    version_form("解锁并保留历史", "需按原件修订身高字段名")
    c.wait_text("没有待审数据点。冻结前请查看批次 QC。", timeout=45)
    c.wait_idle()
    state = step(c, scenario, "25-regress-unlocked", study, FILES_UAT, ["0", "2", "2"],
                 "解锁：保留历史，界面提示没有待审数据点；批次可再次修改")
    fz = state["freeze"]
    check(not fz["locked"] and fz["versions"] == [1], "解锁后 locked=False、历史版本仍为 [1]")
    check([e["action"] for e in fz["events"]] == ["FREEZE", "UNLOCK"],
          "版本事件 FREEZE -> UNLOCK")

    # 进入全量视图，选择身高，修订字段为 身高值
    if "采集场景" not in body(c):
        c.checkbox("查看全部记录、修订或解除归并", True)
        c.wait_idle()
    c.wait_text("采集场景", timeout=40)
    chosen =     c.select("选择数据点", "身高")
    c.wait_idle()
    emit(f"  选择数据点 -> {chosen}")
    c.wait_text("修订字段或解除归并", timeout=30)
    c.expander("修订字段或解除归并", True)
    time.sleep(0.4)
    check(_textarea_or_input_exists(c, "字段"), "展开 修订字段或解除归并 后可见字段/单位/选项修订表单")
    fill(c, [("字段", "身高值"), ("修订人", "DM-王"), ("修改原因", "按原件修订字段名")])
    c.press_button("保存并重新待审")
    c.wait_metrics(["1", "1", "2"])
    state = step(c, scenario, "26-regress-height-revised-pending", study, FILES_UAT,
                 ["1", "1", "2"], "全量视图修订身高字段为 身高值 并保存：重新待审，1/1/2")
    edited = next(p for p in state["points"] if p["FIELD"] == "身高值")
    check((edited["REVIEW_STATUS"], edited["REVISION"], edited["UNIT"]) == ("PENDING", 3, "cm"),
          "身高值 PENDING、REVISION=3、UNIT 仍为 cm")
    check(all(r["SOURCE_FIELD"] == "身高" for r in state["rows"] if r["DP_ID"] == edited["DP_ID"]),
          "采集行 SOURCE_FIELD 仍为原文 身高")
    check(state["history_count"] == 5 and state["history"][-1]["actor"] == "DM-王",
          "历史 5 条，末条为修订（DM-王）")

    # 回到卡片视图：修订待审卡
    c.checkbox("查看全部记录、修订或解除归并", False)
    c.wait_idle()
    c.wait_text("待确认：身高值", timeout=40)
    t = body(c)
    check("修订待审" in t and "DP_" not in t, "卡片显示 待确认：身高值 / 修订待审，且不含技术标识")
    state = step(c, scenario, "27-regress-revised-card", study, FILES_UAT, ["1", "1", "2"],
                 "修订后回到卡片视图：待确认：身高值（修订待审），须再次人工确认")
    check(state["cards"][0]["kind"] == "other" and state["cards"][0]["status"] == "修订待审"
          and "independent" in state["cards"][0]["actions"], "卡片为待确认类、修订待审、可独立确认或暂缓")
    check(state["cards"][0]["field"] == "身高值", "卡片字段为修订后的 身高值")

    fill(c, [("独立确认人", "DM-王"), ("独立确认依据", "已核对修订后的身高值")])
    c.press_button("确认当前点独立并复核")
    c.wait_metrics(["0", "1", "3"])
    state = step(c, scenario, "28-regress-height-confirmed", study, FILES_UAT, ["0", "1", "3"],
                 "确认修订后的身高值点：0/1/3，pending=0")
    check(state["pending"] == 0 and state["history_count"] == 6, "pending=0、历史 6 条")
    check(state["history"][-1]["actor"] == "DM-王", "历史末条操作人 DM-王")

    c.checkbox("查看全部记录、修订或解除归并", True)
    c.wait_idle()
    c.wait_text("采集场景", timeout=40)
    version_form("冻结当前版本", "修订后重新核对并冻结")
    c.wait_text("当前批次已冻结", timeout=45)
    c.wait_idle()
    state = step(c, scenario, "29-regress-frozen-v2", study, FILES_UAT, None,
                 "重新冻结为 V2（冻结视图不显示指标行；数据库队列 0/1/3）：V1 快照保留原字段 身高，V2 含 身高值")
    fz = state["freeze"]
    check(fz["locked"] and fz["versions"] == [1, 2], "locked=True、versions=[1, 2]")
    check(fz["snapshots"]["1"]["height_fields"] == ["身高"], "V1 快照保留字段 身高")
    check(fz["snapshots"]["2"]["height_fields"] == ["身高值"], "V2 快照含修订后字段 身高值")
    check([e["action"] for e in fz["events"]] == ["FREEZE", "UNLOCK", "FREEZE"],
          "版本事件 FREEZE -> UNLOCK -> FREEZE")
    return state


def write_state_table():
    lines = ["# Room 02 真实界面实测状态表", "",
             "由 `_tools/room2_evidence.py` 驱动真实 Chrome（headless, CDP）访问本机 Streamlit "
             "`http://127.0.0.1:8512` 后，从应用数据库 `room2/study-review.sqlite` 导出生成。",
             "每个场景均使用独立的新研究号；输入仅 UAT-01 公开样例与 `synthetic/` 合成 DOCX。", "",
             "| 场景 | 步骤 | 研究号 | 需人工/规则通过/人工已审 | 待审点 | 逻辑点 | 采集行 | 审核历史 | 冻结版本 | 锁定 | 证据 | 说明 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in STEPS:
        cell = f"{s['需人工']}/{s['规则通过']}/{s['人工已审']}"
        if s["ui_metrics"] is None:
            cell += "（冻结视图，数据库统计）"
        lines.append(
            f"| {s['scenario']} | {s['step']} | {s['study']} | "
            f"{cell} | {s['pending']} | {s['points']} | "
            f"{s['rows']} | {s['history']} | {s['versions'] or '—'} | "
            f"{'是' if s['locked'] else '否'} | {s['evidence']} | {s['note']} |")
    (STATE / "STATE_TABLE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    emit(f"\nstate table written: {STATE / 'STATE_TABLE.md'} ({len(STEPS)} steps)")


def main():
    global C
    for folder in (SHOTS, STATE, LOGS, SYN):
        folder.mkdir(parents=True, exist_ok=True)
    # 真实应用数据库为本房间运行时数据（.gitignore 已忽略）；每次实测前清空，保证研究号可复现
    for suffix in ("", "-journal", "-wal", "-shm"):
        target = Path(str(DB) + suffix)
        if target.exists():
            target.unlink()
            emit(f"removed previous runtime db file: {target.name}")
    C = CDP(9223)
    C.send("Emulation.setDeviceMetricsOverride",
           {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
    C.send("Page.enable")
    started = time.time()
    emit(f"Room02 real-UI evidence run started {time.strftime('%Y-%m-%d %H:%M:%S')} target={URL}")
    scenario_merge(C)
    scenario_independent(C)
    scenario_defer(C)
    scenario_synth(C)
    scenario_conflict(C, "S5a 冲突阻止归并（单位）", "UAT-R02-CONFLICT-UNIT", "19-conflict-unit-blocked",
                      [SYN / "合成-冲突A-体重kg.docx", SYN / "合成-冲突B-体重cm.docx"], "单位不一致", "单位")
    scenario_conflict(C, "S5b 冲突阻止归并（类型）", "UAT-R02-CONFLICT-TYPE", "20-conflict-type-blocked",
                      [SYN / "合成-冲突C-是否用药单选.docx", SYN / "合成-冲突D-是否用药多选.docx"],
                      "类型不一致", "类型")
    scenario_conflict(C, "S5c 冲突阻止归并（选项）", "UAT-R02-CONFLICT-OPTIONS", "21-conflict-options-blocked",
                      [SYN / "合成-冲突E-状态A.docx", SYN / "合成-冲突F-状态B.docx"], "选项不一致", "选项")
    scenario_regress(C)
    write_state_table()
    emit(f"\nALL STEPS PASSED: {len(STEPS)} steps in {time.time() - started:.1f}s")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit("\n!!!!!!!!!! RUN FAILED !!!!!!!!!!")
        emit(traceback.format_exc())
        sys.exit(1)
    finally:
        (LOGS / "real-ui-run.log").write_text("\n".join(LOG_LINES) + "\n", encoding="utf-8")
