from io import BytesIO
from pathlib import Path
from docx import Document
import pytest
from crf.layout import interpret, detail, audit
from crf import storage


def fixture(rows=(), paragraphs=()):
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    if rows:
        table = doc.add_table(len(rows),len(rows[0]))
        for i,row in enumerate(rows):
            for j,value in enumerate(row):
                table.cell(i,j).text=value
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def read(*args):
    return interpret(fixture(*args),"模拟.docx","study")


MATRIX = [["检查项目","筛选期","基线期","治疗结束"],["体重（kg）","___","","___"],["身高（cm）","","",""]]


def test_matrix():
    r = read(MATRIX)
    rows = detail(r)
    assert len(rows)==6 and len(r.points)==2
    assert [x["VISIT"] for x in rows[:3]]==MATRIX[0][1:]
    assert rows[2]["SOURCE_COLUMN"]==4 and rows[2]["UNIT"]=="kg"
    assert len({x["LOCATION"] for x in rows})==6
    assert all(x["LABEL_LOCATION"]!=x["LOCATION"] for x in rows)
    assert not any(q["code"]=="UNKNOWN_TABLE" for q in audit(r))


def test_record_persistence():
    r = read([["No.","Measurement Date","Weight","Unit"],["1","YYYY-MM-DD","___","kg"],["2","","","kg"]])
    db = storage.connect(":memory:")
    saved = storage.load(db,storage.save(db,r))
    rows = detail(saved)
    assert rows==detail(r)
    assert [x["RECORD_INDEX"] for x in rows]==["1","1","2","2"]
    assert [x["RESPONSE_TYPE"] for x in rows]==["DATE","NUMBER"]*2
    assert rows[0]["UNIT"]==""
    assert len(saved.points)==2


def test_result():
    rows = detail(read([["检查项目","检查结果","单位"],["体重","___","kg"],["身高","","cm"]]))
    assert [(x["FIELD"],x["UNIT"]) for x in rows]==[("体重","kg"),("身高","cm")]


def test_partial_fallback():
    r = read([["Item","Visit 1","Visit 2"],["Weight","___","see note"]])
    assert any(q["code"]=="TABLE_REVIEW" for q in audit(r))
    assert any(o.SOURCE_PROMPT=="see note" for o in r.occurrences)
    assert all(x["LAYOUT_TYPE"]=="UNRESOLVED_TABLE" for x in detail(r))


@pytest.mark.parametrize("texts",[
    ["是否测量？","○是","○否","如是，请填写：","测量日期：___"],
    ["Measured?","○Yes ○No","If yes, Date: ___"]])
def test_condition(texts):
    r = read([],texts)
    parent,child = detail(r)
    assert len(parent["RESPONSE_OPTIONS"])==2
    assert child["PARENT_DP_ID"]==parent["DP_ID"]
    assert child["RESPONSE_TYPE"]=="DATE"
    assert "CONDITION_REVIEW" in {q["code"] for q in audit(r)}


def test_orphan():
    assert "MISSING_PARENT" in {q["code"] for q in audit(read([],["若否，原因：___"]))}


def test_ui_matrix(tmp_path,monkeypatch):
    from streamlit.testing.v1 import AppTest
    connect = storage.connect
    monkeypatch.setattr(storage,"connect",lambda path: connect(tmp_path/"ui.sqlite"))
    app = Path(__file__).resolve().parents[2]/"review_layout.py"
    ui = AppTest.from_file(str(app),default_timeout=30).run()
    ui.text_input[0].set_value("S")
    ui.file_uploader[0].upload("matrix.docx",fixture(MATRIX)).run()
    ui.button[0].click().run()
    assert not ui.exception and len(ui.dataframe[1].value)==6
    assert len(ui.get("download_button"))==2
    fields = {x.label:x for x in ui.text_input}
    fields["字段"].set_value("复核体重")
    fields["修改人"].set_value("reviewer")
    fields["原因"].set_value("测试")
    ui.button[-1].click().run()
    assert not ui.exception
    db = connect(tmp_path/"ui.sqlite")
    rows = detail(storage.load(db,1))
    assert sum(x["FIELD"]=="复核体重" for x in rows)==3
    assert all(x["SOURCE_FIELD"]=="体重" for x in rows[:3])
    assert rows[2]["SOURCE_COLUMN"]==4 and rows[2]["VISIT"]=="治疗结束"
    db.close()


def test_unclear_unit():
    r = read([["序号","单位","日期","结果"],["1","kg","YYYY-MM-DD","___"]])
    assert all(not x["UNIT"] for x in detail(r))
    assert "UNIT_LINK_REVIEW" in {q["code"] for q in audit(r)}


def test_dangling_condition():
    r = read([],["Measured? ○Yes ○No","If yes:"])
    assert "UNRESOLVED_INSTRUCTION" in {q["code"] for q in audit(r)}


def test_unassigned_heading():
    doc = Document()
    doc.add_heading("是否测量？",1)
    buf = BytesIO()
    doc.save(buf)
    r = interpret(buf.getvalue(),"sim.docx","study")
    assert "UNASSIGNED_PROMPT" in {q["code"] for q in audit(r)}


def test_separate_forms():
    doc = Document()
    for form in ["用药记录","手术记录"]:
        doc.add_heading(form,1)
        doc.add_paragraph("开始日期：YYYY-MM-DD")
    buf = BytesIO()
    doc.save(buf)
    r = interpret(buf.getvalue(),"forms.docx","study")
    assert len(r.points)==2 and all(not p.UNIT for p in r.points.values())

