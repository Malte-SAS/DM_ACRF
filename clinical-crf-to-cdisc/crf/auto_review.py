"""Exception review for initial, unmodified Phase 1 data points."""
from . import freeze
from .workflow import snapshot, _record
from .models import Point
from .coverage import check_coverage
from .triage import reasons

ACTOR = "SYSTEM:CRF_RULES_V1"


def screen(db,sid,files):
    version = db.execute("PRAGMA data_version").fetchone()[0]
    data = snapshot(db,sid)
    data["coverage"] = check_coverage(data,files)
    review = reasons(data)
    passed = []
    for key, item in data["points"].items():
        if item["REVIEW_STATUS"]!="PENDING":
            continue
        if item["REVISION"]!=1:
            review[key] = ["修订、拆分或归并后须确认"]
        if not review.get(key,["未分类"]):
            passed.append(Point(**item))
    if passed:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if freeze.locked(db,sid) or db.execute("PRAGMA data_version").fetchone()[0]!=version:
                raise ValueError("批次已变更，请重新打开")
            for p in passed:
                _record(db,sid,p,"REVIEWED",ACTOR,
                        f"采集规则 v1 自动通过，类型 {p.RESPONSE_TYPE}，来源及结构检查通过，无待判冲突")
        data = snapshot(db,sid)
        data["coverage"] = check_coverage(data,files)
    return data,review


def queue(data,review):
    last = {h["dp"]:h for h in data["history"]}
    result = []
    for key,p in data["points"].items():
        event = last.get(key,{})
        pending = p["REVIEW_STATUS"]=="PENDING"
        status = "需人工" if pending else ("规则通过" if event.get("actor")==ACTOR else "人工已审")
        why = "、".join(review.get(key,[])) or "请核实采集上下文"
        result.append({"字段":p["FIELD"],"状态":status,"依据":why if pending else event.get("reason",""),"DP_ID":key})
    return result
