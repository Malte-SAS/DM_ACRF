"""Deterministic exceptions for first-pass acquisition review."""
from collections import defaultdict
import re
from .parser import UNIT


def reasons(data):
    flags = {k:set() for k in data["points"]}
    rows = defaultdict(list)
    same = defaultdict(set)
    blocks = {b["location"]:b for b in data["blocks"]}
    for row in data["rows"]:
        k = row["DP_ID"]
        rows[k].append(row)
        same[re.sub(r"\s+", "", row["FIELD"]).casefold()].add(k)
    for keys in list(same.values()) + list(data["candidates"].values()):
        if len(keys)>1:
            for k in keys:
                flags[k].add("同名候选需判断是否归并")
    checks = [q for q in data["qc"] if q["code"] not in ("DUPLICATE","ESTIMATED_PAGES")]
    checks += [q for q in data.get("coverage",[]) if q.get("severity")!="INFO"]
    for k,p in data["points"].items():
        out = flags[k]
        if "coverage" not in data or not rows[k]:
            out.add("缺少独立核查或采集来源")
        if p["REVISION"]!=1 or any(a!=k and v==k for a,v in data["source_ids"].items()):
            out.add("修订或归并后需复核")
        scenes = set()
        for r in rows[k]:
            loc = r["LOCATION"]
            layout = r.get("LAYOUT_TYPE")
            if not r["FIELD"].strip() or loc not in blocks or not r.get("SOURCE_SHA256"):
                out.add("字段或来源不完整")
            if layout not in ("PARAGRAPH","RESULT","MATRIX","REPEAT") or r.get("PARSE_CONFIDENCE") not in ("MEDIUM","HIGH"):
                out.add("布局或解析可信度不足")
            if r.get("CONDITION") or r.get("PARENT_DP_ID"):
                out.add("条件采集需确认")
            scene = (r["VISIT"].strip().casefold(),r.get("RECORD_INDEX",""))
            if scene in scenes:
                out.add("同一场景重复采集")
            scenes.add(scene)
            for q in checks:
                where = q.get("location","")
                if q.get("dp")==k or loc==where or loc.startswith(where+"/") or loc.startswith(where+"#") or (
                    q["code"]=="UNIT_LINK_REVIEW" and loc.split("/w:tc")[0]==where.split("/w:tc")[0]):
                    out.add("核查异常 "+q["code"])
            prompt = r["SOURCE_PROMPT"]
            kind = r["RESPONSE_TYPE"]
            if kind=="NUMBER":
                if not re.fullmatch(UNIT,p["UNIT"],re.I) or (layout=="PARAGRAPH" and not re.search("[_＿]",prompt)):
                    out.add("数值单位或填写位置不明确")
            elif kind=="DATE":
                if not re.search(r"YYYY[-./年 ]?MM[-./月 ]?DD|[_＿]+年[_＿]+月[_＿]+日",prompt,re.I):
                    out.add("日期格式需确认")
            elif kind=="SINGLE":
                opts = [v.strip().casefold() for v in p["RESPONSE_OPTIONS"]]
                if len(opts)<2 or not all(opts) or len(set(opts))!=len(opts) or len(re.findall("[○◯●◎]",prompt))!=len(opts):
                    out.add("单选标记或选项需确认")
            else:
                out.add("响应类型需确认")
    return {k:sorted(v) for k,v in flags.items()}
