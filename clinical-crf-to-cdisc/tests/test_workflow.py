from io import BytesIO
from pathlib import Path
import pytest
from docx import Document
from crf import storage
from crf.workflow import intake,snapshot,decide,unlink


def source(n,unit="kg"):
    doc = Document()
    doc.add_heading(f"访视{n}",1)
    doc.add_paragraph("体重：___ "+unit)
    b = BytesIO()
    doc.save(b)
    return ("same.docx",b.getvalue())


@pytest.fixture
def batch():
    db = storage.connect(":memory:")
    files = [source(1),source(2)]
    return db,intake(db,"A",files),files


def test_manifest(batch):
    db,sid,files = batch
    assert intake(db,"A",files[::-1])==sid
    data = snapshot(db,sid)
    assert len(data["points"])==len(data["sources"])==2
    assert len(data["candidates"])==1 and data["pending"]==2
    assert len({row["LOCATION"] for row in data["rows"]})==2
    assert len({row["SOURCE_XPATH"] for row in data["rows"]})==1
    assert all(q["code"]!="TRACE_MISSING" for q in data["qc"])
    assert intake(db,"B",files)!=sid


def test_review(batch):
    db,sid,files = batch
    a,b = storage.load(db,sid).points.values()
    with pytest.raises(ValueError):
        decide(db,sid,a,b,"","reason")
    decide(db,sid,a,b,"dm","same concept")
    merged = snapshot(db,sid)
    assert len(merged["points"])==merged["pending"]==1
    assert len({row["SOURCE_DP_ID"] for row in merged["rows"]})==2
    assert all(row["DP_ID"]==b.DP_ID and not row["mappings"] if "mappings" in row
               else row["DP_ID"]==b.DP_ID and not row["SDTM_VARIABLE"] for row in merged["rows"])
    with pytest.raises(ValueError):
        decide(db,sid,b,b,"dm","stale")
    current = storage.load(db,sid).points[b.DP_ID]
    decide(db,sid,current,current,"dm","verified")
    assert snapshot(db,sid)["pending"]==0
    unlink(db,sid,a.DP_ID,storage.load(db,sid).points[b.DP_ID],"dm","different context")
    restored = snapshot(db,sid)
    assert len(restored["history"])==5 and restored["pending"]==2
    assert all(row["SOURCE_DP_ID"]==row["DP_ID"] for row in restored["rows"])


def test_reject(batch):
    db,sid,files = batch
    for bad in [files+[files[0]],files+[("z.docx",b"bad")]]:
        with pytest.raises(ValueError):
            intake(db,"A",bad)
    assert db.execute("SELECT count(*) FROM study").fetchone()==(1,)
    sid = intake(db,"A",[files[0],source(2,"mg")])
    a,b = storage.load(db,sid).points.values()
    with pytest.raises(ValueError):
        decide(db,sid,a,b,"dm","unit mismatch")


def test_study_ui(tmp_path,monkeypatch):
    from streamlit.testing.v1 import AppTest
    connect = storage.connect
    monkeypatch.setattr(storage,"connect",lambda path:connect(tmp_path/"study.sqlite"))
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[2]/"study_review.py"),default_timeout=30).run()
    ui.text_input[0].set_value("A")
    ui.file_uploader[0].upload("a.docx",source(1)[1]).upload("b.docx",source(2)[1]).run()
    ui.button[0].click().run()
    assert not ui.exception and len(ui.dataframe[0].value)==2
    ui.selectbox[1].select_index(1).run()
    ui.text_input[1].set_value("reviewer")
    ui.text_input[2].set_value("confirmed")
    ui.button[1].click().run()
    assert not ui.exception and len(ui.selectbox[0].options)==1
    assert len(ui.get("download_button"))==2
