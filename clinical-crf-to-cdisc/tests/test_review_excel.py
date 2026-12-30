from io import BytesIO
from openpyxl import load_workbook
from crf.review_excel import workbook
from crf.workflow import intake,snapshot
from crf.storage import connect
from docx import Document


def test_empty_export():
    w = load_workbook(BytesIO(workbook({})))
    assert w.active.title=="复核概览"
    assert w["采集明细"].max_row==1 and w["采集明细"].freeze_panes=="B2"


def test_long_and_untrusted():
    text = "=123"+"🙂"*34000
    w = load_workbook(BytesIO(workbook({"study":"=1+1","rows":[{"SOURCE_PROMPT":text,"FIELD":"#REF!"}]})))
    assert w.active["B2"].value=="=1+1"
    assert "".join(row[2] for row in list(w["长文本"].values)[1:])==text
    assert not any(c.data_type in ("f","e") for s in w for row in s for c in row)


def test_snapshot_export():
    doc = Document()
    doc.add_paragraph("体重：___ kg")
    buf = BytesIO()
    doc.save(buf)
    db = connect(":memory:")
    data = snapshot(db,intake(db,"研究",[("表单.docx",buf.getvalue())]))
    w = load_workbook(BytesIO(workbook(data)))
    assert w["逻辑数据点"]["B2"].value=="体重"
    assert w["采集明细"]["C2"].value=="表单.docx"
    assert w["文件清单"]["B2"].value==data["sources"][0]["sha256"]
    db.close()
