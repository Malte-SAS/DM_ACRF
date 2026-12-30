"""Append-only local review versions with persistent batch write guards."""
import hashlib
import json

from .workflow import snapshot


def init(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS registry_event(
            seq INTEGER PRIMARY KEY, study INTEGER NOT NULL REFERENCES study(id),
            version INTEGER NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL,
            reason TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
            payload TEXT, sha256 TEXT, UNIQUE(study,version,action))""")
        for op in ("UPDATE","DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS registry_event_{op}
                BEFORE {op} ON registry_event
                BEGIN SELECT RAISE(ABORT,'版本历史只读'); END""")
        for table in ("study","data_point","data_point_occurrence","review_history",
                      "mapping","crf_section","crf_form"):
            key = "id" if table=="study" else "study"
            for op, refs in (("INSERT",["NEW"]),("UPDATE",["OLD","NEW"]),("DELETE",["OLD"])):
                check = " OR ".join(
                    f"(SELECT action FROM registry_event WHERE study={ref}.{key} "
                    "ORDER BY seq DESC LIMIT 1)='FREEZE'" for ref in refs)
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS guard_{table}_{op}
                    BEFORE {op} ON {table} WHEN {check}
                    BEGIN SELECT RAISE(ABORT,'批次已冻结，请先解锁'); END""")


def locked(db,sid):
    row = db.execute("SELECT action FROM registry_event WHERE study=? ORDER BY seq DESC LIMIT 1",
                     (sid,)).fetchone()
    return bool(row and row[0]=="FREEZE")


def versions(db,sid):
    return [v for v, in db.execute(
        "SELECT version FROM registry_event WHERE study=? AND action='FREEZE' ORDER BY version",(sid,))]


def events(db,sid):
    cur = db.execute("""SELECT version,action,actor,reason,created,sha256
                        FROM registry_event WHERE study=? ORDER BY seq""",(sid,))
    return [dict(zip((d[0] for d in cur.description),row)) for row in cur]


def read(db,sid,version):
    row = db.execute("""SELECT payload,sha256 FROM registry_event
                        WHERE study=? AND version=? AND action='FREEZE'""",(sid,version)).fetchone()
    if not row or hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:
        raise ValueError("版本缺失或快照校验失败")
    return json.loads(row[0])


def _log(db,sid,v,action,actor,reason,payload=None):
    if not actor.strip() or not reason.strip():
        raise ValueError("请输入版本操作人及操作依据")
    digest = hashlib.sha256(payload.encode()).hexdigest() if payload else None
    db.execute("""INSERT INTO registry_event(study,version,action,actor,reason,payload,sha256)
                  VALUES(?,?,?,?,?,?,?)""",(sid,v,action,actor.strip(),reason.strip(),payload,digest))


def freeze(db,sid,data,actor,reason):
    from .standards import profile
    # snapshot owns its read transaction. Detect other writers through the lock acquisition.
    revision = db.execute("PRAGMA data_version").fetchone()[0]
    current = snapshot(db,sid)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if locked(db,sid):
            raise ValueError("已冻结")
        current["standards"] = profile(db,sid)
        current["coverage"] = data.get("coverage")
        if revision!=db.execute("PRAGMA data_version").fetchone()[0] or current!=data:
            raise ValueError("批次或标准配置已变化，请刷新")
        if not current["rows"] or current["pending"] or not current["sources"]:
            raise ValueError("无采集数据或仍有待审数据点")
        fatal = {"EMPTY_DOCUMENT","TRACE_MISSING","EMPTY_FIELD","UNKNOWN_TYPE","NO_POINTS",
                 "OPTIONS_INCOMPLETE","BROKEN_CONTEXT","MISSING_PARENT","UNRESOLVED_INSTRUCTION",
                 "UNASSIGNED_PROMPT","UNKNOWN_TABLE"}
        if not isinstance(current["coverage"],list) or any(
                q.get("severity") not in ("INFO","WARNING") for q in current["coverage"]):
            raise ValueError("请完成独立覆盖核查并解决错误")
        if any(q["code"] in fatal or q.get("severity")=="ERROR" for q in current["qc"]):
            raise ValueError("请先处理严重解析 QC 问题")
        v = max(versions(db,sid),default=0)+1
        _log(db,sid,v,"FREEZE",actor,reason,json.dumps(current,sort_keys=True,
             ensure_ascii=False,allow_nan=False))
    return v


def unlock(db,sid,actor,reason):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not locked(db,sid):
            raise ValueError("未冻结")
        _log(db,sid,max(versions(db,sid)),"UNLOCK",actor,reason)
