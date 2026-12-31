"""Study-level Phase 1 registry. Each batch is an immutable set of source documents."""
import hashlib
import json
from collections import defaultdict
from .layout import interpret, audit, detail
from .models import Registry
from .storage import load, save


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def intake(db,study,files):
    study = study.strip()
    if not study or not files:
        raise ValueError("需要研究编号和至少一份文件")
    sources = {}
    for name,data in files:
        if not name.lower().endswith(".docx"):
            raise ValueError(f"仅接受 DOCX，已停止导入 {name}")
        sha = hashlib.sha256(data).hexdigest()
        if sha in sources:
            raise ValueError(f"内容重复，请检查 {name} 和 {sources[sha][0]}")
        sources[sha] = (name,data)
    manifest = sorted((name,sha) for sha,(name,_) in sources.items())
    batch = digest([study,manifest,"workflow-1"])
    r = Registry(study=study,filename="batch-"+batch,sha256=batch)
    for filename,sha in manifest:
        try:
            doc = interpret(sources[sha][1],filename,study)
        except Exception as exc:
            raise ValueError(f"{filename} 解析失败，整批未保存。{exc}") from exc
        doc_id = "D"+digest([filename,sha])[:20]
        prefix = doc_id+"#"
        ids = {k:"DP_"+digest([doc_id,k])[:24] for k in doc.points}
        for k,p in doc.points.items():
            p.DP_ID = ids[k]
            r.points[p.DP_ID] = p
        for o in doc.occurrences:
            o.DP_ID = ids[o.DP_ID]
            o.FORM_ID = prefix+o.FORM_ID
            o.SECTION_ID = prefix+o.SECTION_ID
            o.LOCATION = prefix+o.LOCATION
            r.occurrences.append(o)
        for block in doc.blocks:
            block.update(document=doc_id,source_file=filename,sha256=sha,xpath=block["location"])
            block["location"] = prefix+block["location"]
            if "linked" in block:
                block["linked"] = [prefix+x for x in block["linked"]]
            ctx = block.setdefault("context",{})
            ctx.update(SOURCE_DOCUMENT=doc_id,SOURCE_SHA256=sha,SOURCE_XPATH=block["xpath"])
            for key in ("PARENT_LOCATION","LABEL_LOCATION","HEADER_LOCATION","INSTRUCTION_LOCATION","REPEAT_GROUP_ID"):
                if ctx.get(key):
                    ctx[key] = prefix+ctx[key]
            if ctx.get("PARENT_DP_ID"):
                ctx["PARENT_DP_ID"] = ids[ctx["PARENT_DP_ID"]]
            r.blocks.append(block)
        for issue in doc.issues:
            r.issues.append(issue | {"location":prefix+issue["location"]})
        if not doc.occurrences:
            r.issues.append(dict(code="EMPTY_DOCUMENT",location=prefix))
        r.blocks.append(dict(type="source",location=prefix,table="",source_file=filename,
                             document=doc_id,sha256=sha))
    return save(db,r)


def decide(db,sid,point,target,actor,reason):
    """Confirm distinct identity or link a provisional point to another active identity."""
    if not actor.strip() or not reason.strip():
        raise ValueError("需要审核人和依据")
    with db:
        db.execute("BEGIN IMMEDIATE")
        r = load(db,sid)
        p = r.points[point.DP_ID]
        if p != point or r.points[target.DP_ID]!=target:
            raise ValueError("记录已变化，请刷新")
        _decide_in_tx(db,sid,r,p,r.points[target.DP_ID],actor,reason)


def _validate_distinct(r,p,target):
    """独立确认/归并共用的前置校验（只读，不写库）。"""
    if target.REVIEW_STATUS.startswith("LINK:") or p.REVIEW_STATUS.startswith("LINK:"):
        raise ValueError("请先解除已有归并")
    if p.DP_ID!=target.DP_ID:
        if any(x.REVIEW_STATUS=="LINK:"+p.DP_ID for x in r.points.values()):
            raise ValueError("该数据点已有从属来源，不能再次归并")
        if (p.RESPONSE_TYPE,p.RESPONSE_OPTIONS,p.UNIT)!=(target.RESPONSE_TYPE,target.RESPONSE_OPTIONS,target.UNIT):
            raise ValueError("类型、选项或单位不同，请先核对")


def _decide_in_tx(db,sid,r,p,target,actor,reason):
    """在调用方已开启的事务内执行一次判定，不自行提交或回滚。

    返回 ``(updated_p, updated_target)``；调用方负责维护 ``r.points`` 与事务边界。
    """
    _validate_distinct(r,p,target)
    status = "REVIEWED" if p.DP_ID==target.DP_ID else "LINK:"+target.DP_ID
    updated = _record(db,sid,p,status,actor,reason)
    if status.startswith("LINK:"):
        updated_target = _record(db,sid,target,"PENDING",actor,reason)
    else:
        updated_target = updated
    return updated, updated_target


def _record(db,sid,p,status,actor,reason):
    updated = p.model_copy(update={"REVISION":p.REVISION+1,"REVIEW_STATUS":status})
    db.execute("UPDATE data_point SET payload=?, revision=? WHERE study=? AND id=?",
               (updated.model_dump_json(exclude={"mappings"}),updated.REVISION,sid,p.DP_ID))
    db.execute("INSERT INTO review_history VALUES(?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
               (sid,p.DP_ID,updated.REVISION,actor,reason,p.model_dump_json(),updated.model_dump_json()))
    return updated


def snapshot(db,sid):
    with db:
        db.execute("BEGIN")
        r = load(db,sid)
        cur = db.execute("SELECT * FROM review_history WHERE study=? ORDER BY rowid",(sid,))
        history = [dict(zip([c[0] for c in cur.description],row)) for row in cur]
    docs = [b for b in r.blocks if b["type"]=="source"]
    canonical = {k:p.REVIEW_STATUS[5:] if p.REVIEW_STATUS.startswith("LINK:") else k
                 for k,p in r.points.items()}
    source_keys = [o.DP_ID for o in r.occurrences]
    grouped = defaultdict(set)
    for o in r.occurrences:
        o.DP_ID = canonical[o.DP_ID]
        if o.SOURCE_FIELD:
            grouped[o.SOURCE_FIELD.strip().casefold()].add(o.DP_ID)
    for b in r.blocks:
        ctx = b.get("context",{})
        if ctx.get("PARENT_DP_ID"):
            ctx["PARENT_DP_ID"] = canonical[ctx["PARENT_DP_ID"]]
    provisional = r.points
    r.points = {k:p for k,p in provisional.items() if canonical[k]==k}
    # Per-document provenance must be checked against its own manifest.
    issues = [q for q in audit(r) if q["code"]!="TRACE_MISSING"]
    rows = detail(r)
    index = {d["document"]:d for d in docs}
    for row,source_key in zip(rows,source_keys):
        row["SOURCE_DP_ID"] = source_key
        d = index.get(row.get("SOURCE_DOCUMENT"))
        if not d or d["sha256"]!=row["SOURCE_SHA256"] or d["source_file"]!=row["SOURCE_FILE"] or (
                d["document"]+"#"+row["SOURCE_XPATH"]!=row["LOCATION"]):
            issues.append(dict(code="TRACE_MISSING",location=row["LOCATION"]))
    candidates = {label:sorted(keys) for label,keys in grouped.items() if len(keys)>1}
    return dict(provisional={k:p.model_dump() for k,p in provisional.items()},batch=r.sha256,study=r.study,versions=r.versions.model_dump(),sources=docs,
                points={k:p.model_dump() for k,p in r.points.items()},rows=rows,
                blocks=r.blocks,source_ids=canonical,history=history,qc=issues,candidates=candidates,
                pending=sum(p.REVIEW_STATUS!="REVIEWED" for p in r.points.values()),
                scope="PHASE1_REVIEW_ONLY")



def unlink(db,sid,alias,target,actor,reason):
    if not actor.strip() or not reason.strip():
        raise ValueError("需要审核人和依据")
    with db:
        db.execute("BEGIN IMMEDIATE")
        points = load(db,sid).points
        if points[target.DP_ID]!=target or points[alias].REVIEW_STATUS!="LINK:"+target.DP_ID:
            raise ValueError("归并已变化，请刷新")
        for point in (points[alias],target):
            _record(db,sid,point,"PENDING",actor,reason)
