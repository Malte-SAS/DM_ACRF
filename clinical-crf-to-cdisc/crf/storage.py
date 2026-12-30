import sqlite3
import json
from pathlib import Path
from .models import Registry, Point, Mapping


def connect(path):
    db = sqlite3.connect(path)
    db.executescript(Path(__file__).with_name("schema.sql").read_text("utf8"))
    return db


def save(db, r):
    list(r.rows())
    with db:
        cur = db.execute("INSERT OR IGNORE INTO study VALUES(NULL,?,?,?,?,?,?)",
                         (r.study,r.filename,r.sha256,r.versions.model_dump_json(),
                          json.dumps(r.blocks),json.dumps(r.issues)))
        if not cur.rowcount:
            return db.execute("SELECT id FROM study WHERE name=? AND filename=? AND digest=?",
                              (r.study,r.filename,r.sha256)).fetchone()[0]
        sid = cur.lastrowid
        for key,p in r.points.items():
            db.execute("INSERT INTO data_point VALUES(?,?,?,?)",
                       (sid,key,p.REVISION,p.model_dump_json(exclude={"mappings"})))
            for m in p.mappings:
                db.execute("INSERT INTO mapping VALUES(?,?,?)",(sid,key,m.model_dump_json()))
        for o in r.occurrences:
            db.execute("INSERT OR IGNORE INTO crf_form VALUES(?,?,?,?)",(sid,o.FORM_ID,o.FORM,o.VISIT))
            db.execute("INSERT OR IGNORE INTO crf_section VALUES(?,?,?,?)",(sid,o.SECTION_ID,o.FORM_ID,o.SECTION))
            db.execute("INSERT INTO data_point_occurrence VALUES(?,?,?,?,?)",
                       (sid,o.DP_ID,o.SECTION_ID,o.LOCATION,o.model_dump_json()))
    return sid


def load(db,sid):
    _,name,file,digest,v,b,i = db.execute("SELECT * FROM study WHERE id=?",(sid,)).fetchone()
    r = Registry(study=name,filename=file,sha256=digest,versions=json.loads(v),
                 blocks=json.loads(b),issues=json.loads(i),
                 occurrences=[json.loads(x) for x, in db.execute(
                     "SELECT payload FROM data_point_occurrence WHERE study=? ORDER BY rowid",(sid,))])
    for k,x in db.execute("SELECT id,payload FROM data_point WHERE study=?",(sid,)):
        r.points[k] = Point.model_validate_json(x)
    for k,x in db.execute("SELECT dp,payload FROM mapping WHERE study=? ORDER BY rowid",(sid,)):
        r.points[k].mappings.append(Mapping.model_validate_json(x))
    return r


def edit(db,sid,p,actor,reason,**changes):
    if not actor.strip() or not reason.strip() or changes.keys()-{
        "FIELD","UNIT","RESPONSE_TYPE","RESPONSE_OPTIONS","REVIEW_STATUS"}:
        raise ValueError("请填写修改人和原因，并核对编辑字段")
    new = Point(**(p.model_dump() | changes | {"REVISION":p.REVISION+1}))
    with db:
        cur = db.execute("UPDATE data_point SET payload=?,revision=? WHERE study=? AND id=? AND revision=?",
                         (new.model_dump_json(exclude={"mappings"}),new.REVISION,sid,p.DP_ID,p.REVISION))
        if not cur.rowcount:
            raise ValueError("版本已变化，请刷新")
        db.execute("INSERT INTO review_history VALUES(?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                   (sid,p.DP_ID,new.REVISION,actor,reason,p.model_dump_json(),new.model_dump_json()))
