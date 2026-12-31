"""中文业务问题卡片：把待审数据点组织为原文对照的业务问题。

纯函数层：输入为 ``crf.workflow.snapshot`` / ``crf.auto_review.screen`` 返回的快照字典与
待审原因字典，输出为可序列化的卡片字典。不读写数据库、不依赖 Streamlit。

三类主卡片：
- ``same_name``        同名判断：多份文件/多个位置出现同名字段，并排展示两侧单位、上下文与原文；
- ``missing_unit``     单位缺失：数值字段未注明单位，只允许人工修订或暂缓，系统不猜测单位；
- ``missing_options``  选项不明：选项缺失/为空/重复或与原文标记不符，只允许人工修订或暂缓；
- ``other``            其他待人工确认（修订后、暂缓后、条件/布局等），可确认独立或暂缓。
"""
from __future__ import annotations

import json
import re

from crf.auto_review import ACTOR
from crf.parser import MARK, UNIT

TYPE_LABELS = {
    "NUMBER": "数值", "DATE": "日期", "TEXT": "文本",
    "SINGLE": "单选", "MULTIPLE": "多选", "UNKNOWN": "未识别",
}
LAYOUT_LABELS = {
    "MATRIX": "矩阵表", "RESULT": "结果表", "REPEAT": "重复记录表",
    "PARAGRAPH": "段落", "UNRESOLVED_TABLE": "未识别表格",
}
CONFIDENCE_LABELS = {"HIGH": "高", "MEDIUM": "中", "LOW": "低"}
KIND_LABELS = {
    "same_name": "同名判断", "missing_unit": "单位缺失",
    "missing_options": "选项不明", "other": "待确认",
}
ACTION_LABELS = {
    "merge": "归并（明确保留项与依据）",
    "independent": "逐条确认独立并复核",
    "defer": "暂缓（保持待审）",
    "revise": "修订定义（由人工填写，不猜填）",
}
REASON_LABELS = {
    "修订、拆分或归并后须确认": "已修订、拆分、归并或暂缓，需再次人工确认",
    "修订或归并后需复核": "已修订、拆分、归并或暂缓，需再次人工确认",
    "同名候选需判断是否归并": "同名候选，需判断是否同一概念",
    "数值单位或填写位置不明确": "数值字段的单位或填写位置不明确",
    "单选标记或选项需确认": "选项标记不完整或需人工确认",
    "响应类型需确认": "响应类型无法确定",
}


def _blocks(data):
    return {b["location"]: b for b in data.get("blocks", []) if b.get("location")}


def _block_text(blocks, location):
    if not location:
        return ""
    return (blocks.get(location) or {}).get("text") or ""


def _last_history(data):
    last = {}
    for item in data.get("history", []):
        last[item["dp"]] = item
    return last


def original_text(row, blocks):
    """返回一条采集的原文展示文本（保留原文，不推断、不改写）。"""
    prompt = (row.get("SOURCE_PROMPT") or "").strip()
    layout = row.get("LAYOUT_TYPE") or ""
    if (row.get("SOURCE_TABLE") or layout in ("MATRIX", "RESULT", "REPEAT")
            or row.get("LABEL_LOCATION") or row.get("HEADER_LOCATION")):
        header = _block_text(blocks, row.get("HEADER_LOCATION")).strip()
        label = _block_text(blocks, row.get("LABEL_LOCATION")).strip()
        prefix = " · ".join(x for x in (header, label) if x)
        if prompt:
            return f"{prefix}：{prompt}" if prefix else prompt
        return f"{prefix}：（空白）" if prefix else "（空白）"
    return prompt or _block_text(blocks, row.get("LOCATION")).strip() or "（空白）"


def _merge_event(data, dp, event):
    """该待审记录是否来自归并：同一版本同时写入了从属来源 LINK:dp 的历史。"""
    rev, actor, reason = event.get("revision"), event.get("actor"), event.get("reason")
    for item in data.get("history", []):
        if item.get("dp") == dp or item.get("revision") != rev:
            continue
        if item.get("actor") != actor or item.get("reason") != reason:
            continue
        try:
            current = json.loads(item.get("current") or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(current, dict) and current.get("REVIEW_STATUS") == "LINK:" + dp:
            return True
    return False


def side_status(data, dp, point, last):
    """业务语言状态：待审 / 暂缓待审 / 修订待审 / 归并后待审 / 规则通过 / 人工已审 / 已归并。"""
    status = point["REVIEW_STATUS"]
    if status.startswith("LINK:"):
        return "已归并至其他数据点"
    if status == "PENDING":
        event = last.get(dp)
        if point["REVISION"] > 1 and event and event.get("revision") == point["REVISION"]:
            if str(event.get("reason", "")).startswith("暂缓"):
                return "暂缓待审"
            return "归并后待审" if _merge_event(data, dp, event) else "修订待审"
        return "待审"
    event = last.get(dp) or {}
    return "规则通过" if event.get("actor") == ACTOR else "人工已审"


def _valid_unit(unit):
    unit = (unit or "").strip()
    return bool(unit) and re.fullmatch(UNIT, unit, re.I) is not None


def option_issue(point, rows=()):
    """选项不明/缺选项的原因；无问题返回空串。"""
    raw = list(point.get("RESPONSE_OPTIONS") or [])
    options = [o.strip() for o in raw]
    if len(options) < 2:
        return f"仅识别到 {len(options)} 个选项，少于两个"
    blanks = [str(i + 1) for i, o in enumerate(raw) if not o.strip()]
    if blanks:
        return "第 " + "、".join(blanks) + " 个选项框为空，缺少选项文字"
    if len({o.casefold() for o in options}) != len(options):
        return "存在重复选项"
    for row in rows:
        marks = len(re.findall(MARK, row.get("SOURCE_PROMPT") or ""))
        if marks and marks != len(options):
            return f"原文有 {marks} 个选项框，仅识别到 {len(options)} 个选项"
    return ""


def build_side(data, dp, blocks=None, last=None):
    """构建一条数据点的原文对照视图（含全部采集场景）。"""
    blocks = _blocks(data) if blocks is None else blocks
    last = _last_history(data) if last is None else last
    point = data["points"][dp]
    occurrences = []
    for row in data["rows"]:
        if row["DP_ID"] != dp:
            continue
        occurrences.append({
            "file": row.get("SOURCE_FILE") or "",
            "form": row.get("FORM") or "",
            "section": row.get("SECTION") or "",
            "visit": (row.get("VISIT") or "").strip() or "未注明访视",
            "original": original_text(row, blocks),
            "prompt": row.get("SOURCE_PROMPT") or "",
            "page": row.get("SOURCE_PAGE"),
            "layout": LAYOUT_LABELS.get(row.get("LAYOUT_TYPE"), row.get("LAYOUT_TYPE") or "未注明"),
            "confidence": CONFIDENCE_LABELS.get(row.get("PARSE_CONFIDENCE"),
                                                  row.get("PARSE_CONFIDENCE") or "未注明"),
            "record": row.get("RECORD_INDEX") or "",
            "condition": row.get("CONDITION") or "",
            "location": row.get("LOCATION") or "",
            "source_dp": row.get("SOURCE_DP_ID") or "",
            "xpath": row.get("SOURCE_XPATH") or "",
        })
    files = list(dict.fromkeys(i["file"] for i in occurrences))
    visits = list(dict.fromkeys(i["visit"] for i in occurrences))
    forms = list(dict.fromkeys(i["form"] for i in occurrences if i["form"]))
    options = list(point["RESPONSE_OPTIONS"])
    options_label = " / ".join(o.strip() if o.strip() else "（空白）" for o in options) or "—"
    return {
        "dp_id": dp,
        "field": point["FIELD"] or "未命名字段",
        "type": point["RESPONSE_TYPE"],
        "type_label": TYPE_LABELS.get(point["RESPONSE_TYPE"], point["RESPONSE_TYPE"]),
        "unit": point["UNIT"],
        "unit_label": point["UNIT"].strip() or "未注明",
        "options": options,
        "options_label": options_label,
        "files": files,
        "file_label": "、".join(files) or "未知文件",
        "forms": forms,
        "form_label": "、".join(forms) or "未命名表单",
        "visits": visits,
        "visit_label": "、".join(visits),
        "occurrences": occurrences,
        "occurrence_count": len(occurrences),
        "status": side_status(data, dp, point, last),
        "revision": point["REVISION"],
        "review_status": point["REVIEW_STATUS"],
        "xpath": occurrences[0]["xpath"] if occurrences else "",
        "locations": [i["location"] for i in occurrences],
    }


def conflict_reasons(sides):
    """类型、单位、选项不一致的说明列表；为空表示允许归并。"""
    reasons = []
    for i in range(len(sides)):
        for j in range(i + 1, len(sides)):
            a, b = sides[i], sides[j]
            if a["type"] != b["type"]:
                reasons.append(f"类型不一致：{a['file_label']} 为{a['type_label']}，{b['file_label']} 为{b['type_label']}")
            if a["unit"] != b["unit"]:
                reasons.append(f"单位不一致：{a['file_label']} 为「{a['unit_label']}」，{b['file_label']} 为「{b['unit_label']}」")
            if tuple(a["options"]) != tuple(b["options"]):
                reasons.append(f"选项不一致：{a['file_label']} 为「{a['options_label']}」，{b['file_label']} 为「{b['options_label']}」")
    return list(dict.fromkeys(reasons))


def revise_kind_for(point, rows):
    """当前点是否适合在卡片内修订；返回 missing_unit / missing_options / 空串。"""
    if point["RESPONSE_TYPE"] == "NUMBER" and not _valid_unit(point["UNIT"]):
        return "missing_unit"
    if point["RESPONSE_TYPE"] in ("SINGLE", "MULTIPLE") and option_issue(point, rows):
        return "missing_options"
    return ""


def _classify(point, group, rows):
    if len(group) > 1:
        return "same_name"
    revise = revise_kind_for(point, rows)
    if revise:
        return revise
    return "other"


def _label(kind, field, side):
    return f"{KIND_LABELS[kind]}｜{field}｜{side['file_label']}（{side['occurrence_count']} 次采集）"


def build_card(data, why, dp):
    """把待审数据点 ``dp`` 构建为一张业务问题卡片。

    输入：
      data  crf.workflow.snapshot / crf.auto_review.screen 的快照字典
      why   crf.triage.reasons 的结果（{DP_ID: [原因, ...]}）
      dp    待审数据点的 DP_ID
    输出：卡片字典（见 tests/test_room02_questions.py 的契约用例）。
    """
    why = why or {}
    points = data["points"]
    if dp not in points:
        raise KeyError(dp)
    point = points[dp]
    blocks, last = _blocks(data), _last_history(data)
    rows = [r for r in data["rows"] if r["DP_ID"] == dp]
    candidates = data.get("candidates") or {}
    group = next((list(keys) for keys in candidates.values() if dp in keys), [])
    if len(group) <= 1:
        group = [dp]
    kind = _classify(point, group, rows)
    sides = [build_side(data, k, blocks, last) for k in (group if kind == "same_name" else [dp])]
    current = next(s for s in sides if s["dp_id"] == dp)
    field = current["field"]
    reasons = list(why.get(dp, []))
    reasons_label = "；".join(REASON_LABELS.get(r, r) for r in reasons) or "待人工确认"
    conflicts = []
    revise_kind = ""
    original = current["occurrences"][0]["original"] if current["occurrences"] else "（原文缺失）"

    if kind == "same_name":
        conflicts = conflict_reasons(sides)
        question = f"「{field}」在 {len(sides)} 条记录中同名出现，它们是否同一采集概念？"
        if conflicts:
            suggestion = ("两侧存在不一致，不能归并：" + "；".join(conflicts)
                          + "。请先修订定义或分别确认独立；暂不能判断可暂缓（仍待审）。")
        else:
            suggestion = ("两侧类型、单位、选项一致。判为同一概念：请明确保留哪一条并填写依据后归并"
                          "（归并后保留项回到待审，需再次确认）；判为不同概念：逐条确认独立；"
                          "暂不能判断：暂缓（仍待审）。")
        revise_kind = revise_kind_for(point, rows)
        actions = []
        if not conflicts:
            actions.append("merge")
        actions.extend(["independent", "defer"])
        if revise_kind:
            actions.append("revise")
    elif kind == "missing_unit":
        revise_kind = "missing_unit"
        if current["status"] == "修订待审":
            question = (f"「{field}」已修订为「{current['unit_label']}」，但该单位不在规则自动识别的"
                        "常见单位列表中。请对照原件确认，或继续修订。")
            suggestion = ("核对无误可确认独立并复核；仍需修改可继续修订；暂不能判断可暂缓（仍待审）。"
                          "系统不会猜测、推断或代填单位。")
            actions = ["revise", "independent", "defer"]
        else:
            question = f"原文「{original}」是数值字段，但没有写明单位。该数值应使用什么单位？"
            suggestion = ("请对照原件在下方修订中填写单位；无法确认时暂缓（仍待审）。"
                          "系统不会猜测、推断或代填单位。")
            actions = ["revise", "defer"]
    elif kind == "missing_options":
        issue = option_issue(point, rows)
        revise_kind = "missing_options"
        if current["status"] == "修订待审":
            question = f"原文「{original}」的选项仍需确认：{issue}。请核对并确认，或继续修订。"
            suggestion = ("核对无误可确认独立并复核；仍需修改可继续补全选项；暂不能判断可暂缓（仍待审）。"
                          "系统不会猜测缺失选项。")
            actions = ["revise", "independent", "defer"]
        else:
            question = f"原文「{original}」的选项不完整：{issue}。该问题应包含哪些选项？"
            suggestion = ("请对照原件在下方修订中补全选项（每行一项）并选择单选或多选；无法确认时暂缓（仍待审）。"
                          "系统不会猜测缺失选项。")
            actions = ["revise", "defer"]
    else:
        if current["status"] == "归并后待审":
            question = (f"「{field}」已按同一概念归并，请核对保留项的全部采集与来源，"
                        "确认是否可作为独立数据点复核。")
        elif current["status"] in ("修订待审", "暂缓待审"):
            question = f"「{field}」{current['status']}，请对照原文与当前定义确认是否可作为独立数据点。"
        else:
            question = f"「{field}」需要人工确认：{reasons_label}。"
        suggestion = ("请对照原文核对字段、类型、单位与选项：无误则确认独立并复核；暂不能判断可暂缓（仍待审）；"
                      "需修订字段定义请展开“查看全部记录、修订或解除归并”。")
        actions = ["independent", "defer"]

    return {
        "dp_id": dp,
        "kind": kind,
        "kind_label": KIND_LABELS[kind],
        "field": field,
        "label": _label(kind, field, current),
        "status": current["status"],
        "question": question,
        "suggestion": suggestion,
        "reasons": reasons,
        "reasons_label": reasons_label,
        "actions": actions,
        "action_labels": [ACTION_LABELS[a] for a in actions],
        "sides": sides,
        "current": current,
        "point": dict(point),
        "group": [s["dp_id"] for s in sides],
        "conflicts": conflicts,
        "merge_blocked": bool(kind == "same_name" and conflicts),
        "merge_block_reason": "；".join(conflicts),
        "revise_kind": revise_kind,
    }


def pending_cards(data, why):
    """按队列顺序为每个「需人工」数据点生成卡片；标签保持业务语言且唯一。"""
    from crf.auto_review import queue

    order = [x["DP_ID"] for x in queue(data, why) if x["状态"] == "需人工"]
    cards, seen = [], {}
    for dp in order:
        card = build_card(data, why, dp)
        base = card["label"]
        seen[base] = seen.get(base, 0) + 1
        if seen[base] > 1:
            card["label"] = f"{base} #{seen[base]}"
        cards.append(card)
    return cards
