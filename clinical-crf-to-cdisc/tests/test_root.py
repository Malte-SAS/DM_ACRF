import json
from pathlib import Path
from contextlib import closing
import pytest
from docx import Document
from streamlit.testing.v1 import AppTest
from crf import storage
from crf.snapshot import snapshot


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "模拟.docx"
    doc = Document()
    for visit in ("访视1", "访视2"):
        doc.add_heading(visit, 1)
        doc.add_paragraph("体重：___ kg")
    doc.save(path)
    return path


def test_snapshot(source, tmp_path):
    original = source.read_bytes()
    out = tmp_path / "review"
    saved = snapshot(source, "S1", out)
    data = json.loads((out / "Registry.json").read_text("utf8"))
    assert data["rows"] == list(saved.rows())
    assert any(q["code"] == "DUPLICATE" for q in json.loads((out / "QC.json").read_text("utf8")))
    with pytest.raises(FileExistsError):
        snapshot(source, "S2", out)
    assert source.read_bytes() == original
    with closing(storage.connect(out / "registry.sqlite")) as db:
        assert storage.load(db, 1) == saved


def test_root_upload_edit(source, tmp_path, monkeypatch):
    import app
    db_path = tmp_path / "session.sqlite"
    monkeypatch.setattr(app, "connect", lambda path: storage.connect(db_path))
    entry = Path(__file__).resolve().parents[2] / "phase1.py"
    ui = AppTest.from_file(str(entry), default_timeout=30).run()
    ui.text_input[0].set_value("S1")
    ui.file_uploader[0].upload(source.name, source.read_bytes()).run()
    ui.button[0].click().run()
    assert not ui.exception and len(ui.get("download_button")) == 2
    inputs = {x.label:x for x in ui.text_input}
    for name, value in [("字段","体重值"),("修改人","tester"),("修改原因","复核")]:
        inputs[name].set_value(value)
    ui.button[-1].click().run()
    assert not ui.exception
    with closing(storage.connect(db_path)) as db:
        rows = list(storage.load(db, 1).rows())
        assert len(rows) == 2 and all(row["FIELD"]=="体重值" and row["SOURCE_FIELD"]=="体重" for row in rows)
        assert db.execute("SELECT actor,reason FROM review_history").fetchall()==[("tester","复核")]
