"""Batch-scoped source metadata. No standard content is stored or applied."""
import hashlib
import json
from datetime import date
from pathlib import PureWindowsPath

TARGETS = {"CDASHIG":"2.3","SDTMIG":"3.4","CT":None,"FDA":None}


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS standard_source(
        id INTEGER PRIMARY KEY, study INTEGER NOT NULL REFERENCES study(id),
        standard TEXT NOT NULL, version TEXT NOT NULL, filename TEXT NOT NULL,
        sha256 TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")


    for op in ("UPDATE","DELETE"):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS standard_source_{op}
            BEFORE {op} ON standard_source
            BEGIN SELECT RAISE(ABORT,'标准登记历史只读'); END""")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='registry_event'").fetchone():
        db.execute("""CREATE TRIGGER IF NOT EXISTS standard_source_insert
           BEFORE INSERT ON standard_source WHEN
           (SELECT action FROM registry_event WHERE study=NEW.study ORDER BY seq DESC LIMIT 1)='FREEZE'
           BEGIN SELECT RAISE(ABORT,'批次已冻结'); END""")


def profile(db, sid):
    row = db.execute("SELECT config FROM study WHERE id=?", (sid,)).fetchone()
    if not row:
        raise ValueError("批次不存在")
    config = json.loads(row[0])
    if any(config.get(k) not in (None,v) for k,v in TARGETS.items() if v):
        raise ValueError("批次标准配置与预留版本不一致")
    history = []
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='standard_source'").fetchone():
        cur = db.execute("SELECT * FROM standard_source WHERE study=? ORDER BY id", (sid,))
        history = [dict(zip([c[0] for c in cur.description],r)) for r in cur]
    return {"targets":dict(TARGETS), "current":{h["standard"]:h for h in history},
            "history":history, "status":"REFERENCE_ONLY_UNVERIFIED"}


def register(db, sid, standard, version, filename, content, actor, reason):
    if standard not in TARGETS or not isinstance(version,str):
        raise ValueError("标准名称或版本错误")
    if TARGETS[standard]:
        if version != TARGETS[standard]:
            raise ValueError("不符合本批次预留版本")
    else:
        try:
            if date.fromisoformat(version).isoformat() != version:
                raise ValueError
        except ValueError:
            raise ValueError("请填写发布日期 YYYY-MM-DD") from None
    name = PureWindowsPath(filename).name.strip()
    if not (name and actor.strip() and reason.strip() and content):
        raise ValueError("需要来源文件、登记人和依据")
    fingerprint = hashlib.sha256(content).hexdigest()
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='registry_event'").fetchone():
            from .freeze import locked
            if locked(db,sid):
                raise ValueError("批次已冻结")
        existing = profile(db,sid)
        for record in existing["history"]:
            if record["sha256"]==fingerprint and (standard,version)!=(record["standard"],record["version"]):
                raise ValueError("同一文件已登记为不同标准或版本")
        db.execute("""INSERT INTO standard_source
            (study,standard,version,filename,sha256,actor,reason) VALUES(?,?,?,?,?,?,?)""",
            (sid,standard,version,name,fingerprint,actor.strip(),reason.strip()))
    return profile(db,sid)

