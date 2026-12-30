from io import BytesIO
import sqlite3
import pytest
from docx import Document
from crf.storage import connect, load
from crf.workflow import intake, snapshot, decide
from crf.split import split_occurrence


@pytest.fixture
def batch():
    d = Document()
    for n in (1,2):
        d.add_heading(f"访视{n}",1)
        d.add_paragraph("是否测量？ ○是 ○否")
        d.add_paragraph("如是，测量日期：___")
    buf = BytesIO()
    d.save(buf)
    db = connect(":memory:")
    sid = intake(db,"A",[("input.docx",buf.getvalue())])
    r = load(db,sid)
    first = r.occurrences[0]
    yield db,sid,first.LOCATION,r.points[first.DP_ID]
    db.close()


def test_split_parent(batch):
    db,sid,path,p = batch
    key = split_occurrence(*batch,"DM","核对来源")
    s = snapshot(db,sid)
    a,b,c,d = s["rows"]
    assert b["PARENT_DP_ID"] == a["DP_ID"] == key
    assert d["PARENT_DP_ID"] == c["DP_ID"] == p.DP_ID
    assert a["LOCATION"] == path and a["ORIGINAL_DP_ID"] == p.DP_ID
    assert len(s["history"]) == s["pending"] == 3
    with pytest.raises(ValueError,match="版本"):
        split_occurrence(*batch,"DM","重复")
    with pytest.raises(ValueError,match="仅一次"):
        split_occurrence(db,sid,path,load(db,sid).points[key],"DM","重复")


def test_split_rollback(batch):
    db,sid,path,p = batch
    before = snapshot(db,sid)
    db.execute("CREATE TRIGGER failure BEFORE INSERT ON review_history BEGIN SELECT RAISE(ABORT,'stop'); END")
    with pytest.raises(sqlite3.IntegrityError):
        split_occurrence(*batch,"DM","rollback")
    assert before == snapshot(db,sid)


def test_split_guards(batch):
    db,sid,path,p = batch
    with pytest.raises(ValueError):
        split_occurrence(*batch,"","missing")
    decide(db,sid,p,p,"DM","确认")
    with pytest.raises(ValueError):
        split_occurrence(*batch,"DM","stale")
