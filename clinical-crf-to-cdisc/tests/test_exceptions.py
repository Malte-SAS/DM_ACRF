from io import BytesIO
from pathlib import Path
from docx import Document
from streamlit.testing.v1 import AppTest
import pytest
from crf import storage,freeze,standards
from crf.workflow import intake,decide
from crf.auto_review import screen,queue,ACTOR


def files():
    d = Document()
    t = d.add_table(3,4)
    for i,row in enumerate([["检查项目","筛选期","基线期","治疗结束"],["体重（kg）","___","","___"],["身高（cm）","","",""]]):
        for j,text in enumerate(row):
            t.cell(i,j).text = text
    a = BytesIO()
    d.save(a)
    d = Document()
    d.add_paragraph("体重：___ kg")
    d.add_paragraph("测量日期：YYYY-MM-DD")
    b = BytesIO()
    d.save(b)
    return [("A.docx",a.getvalue()),("B.docx",b.getvalue())]


def db_init():
    db = storage.connect(":memory:")
    freeze.init(db)
    standards.init(db)
    return db


def test_exception_flow():
    db = db_init()
    docs = files()
    sid = intake(db,"S",docs)
    data,why = screen(db,sid,docs)
    assert [x["字段"] for x in queue(data,why) if x["状态"]=="需人工"]==["体重","体重"]
    assert data["pending"]==2 and len(data["history"])==2
    assert all(h["actor"]==ACTOR for h in data["history"])
    assert screen(db,sid,docs)[0]==data
    data["standards"]=standards.profile(db,sid)
    with pytest.raises(ValueError):
        freeze.freeze(db,sid,data,"DM","pending")
    a,b = [p for p in storage.load(db,sid).points.values() if p.FIELD=="体重"]
    decide(db,sid,b,a,"DM","same")
    assert screen(db,sid,docs)[0]["pending"]==1
    p = storage.load(db,sid).points[a.DP_ID]
    decide(db,sid,p,p,"DM","verified")
    data,_ = screen(db,sid,docs)
    data["standards"]=standards.profile(db,sid)
    assert freeze.freeze(db,sid,data,"DM","verified")==1
    assert len(freeze.read(db,sid,1)["history"])==5


def test_edit_requires_review():
    db = db_init()
    docs = files()[:1]
    sid = intake(db,"S",docs)
    assert screen(db,sid,docs)[0]["pending"]==0
    p = next(iter(storage.load(db,sid).points.values()))
    storage.edit(db,sid,p,"dm","correct",FIELD="edited",REVIEW_STATUS="PENDING")
    assert screen(db,sid,docs)[0]["pending"]==1


def test_exceptions_ui(tmp_path,monkeypatch):
    connect = storage.connect
    monkeypatch.setattr(storage,"connect",lambda path:connect(tmp_path/"ui.sqlite"))
    app = Path(__file__).resolve().parents[2]/"exceptions_app.py"
    ui = AppTest.from_file(str(app),default_timeout=30).run()
    ui.text_input[0].set_value("UAT")
    for f in files():
        ui.file_uploader[0].upload(*f)
    ui.run()
    ui.button[0].click().run()
    assert not ui.exception and not ui.error
    assert [str(m.value) for m in ui.metric]==["2","2","0"]
    assert len(ui.selectbox[0].options)==2
    ui.checkbox[0].check().run()
    assert not ui.exception and len(ui.selectbox[0].options)==4


def test_unknown_and_conditional():
    db = db_init()
    d = Document()
    for txt in ["未知字段：___","是否测量？ ○是 ○否","如是，测量日期：YYYY-MM-DD","状态：□正常 □"]:
        d.add_paragraph(txt)
    buf=BytesIO()
    d.save(buf)
    docs=[("uncertain.docx",buf.getvalue())]
    sid=intake(db,"S",docs)
    data,why=screen(db,sid,docs)
    items=[row for row in data["rows"] if row.get("CONDITION") or row["RESPONSE_TYPE"]=="UNKNOWN" or row["FIELD"]=="状态"]
    assert len(items)>=3
    assert all(row["REVIEW_STATUS"]=="PENDING" and why[row["DP_ID"]] for row in items)
