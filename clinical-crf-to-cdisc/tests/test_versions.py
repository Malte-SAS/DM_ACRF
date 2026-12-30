from io import BytesIO
from docx import Document
from crf.parser import parse
from crf.storage import connect, save, load


def test_vertical_merge():
    d = Document()
    t = d.add_table(2,1)
    t.cell(0,0).merge(t.cell(1,0)).text="年龄：___岁"
    buf = BytesIO()
    d.save(buf)
    r = parse(buf.getvalue(),"a.docx","x")
    assert [b["merge"]["vMerge"] for b in r.blocks if b.get("merge")]==["restart","continue"]
    assert len(r.occurrences)==1


def test_document_versions():
    d = Document()
    db = connect(":memory:")
    for i in (1,2):
        d.add_paragraph("名称：___")
        buf = BytesIO()
        d.save(buf)
        assert save(db,parse(buf.getvalue(),"a.docx","x"))==i
    assert len(load(db,1).occurrences)==1 and len(load(db,2).occurrences)==2
