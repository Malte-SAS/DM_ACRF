from io import BytesIO
import sqlite3
import pytest
from docx import Document
from crf import storage, workflow, freeze


@pytest.fixture
def batch():
    from crf import standards
    db = storage.connect(":memory:")
    freeze.init(db)
    standards.init(db)
    doc = Document()
    doc.add_paragraph("体重：___ kg")
    buf = BytesIO()
    doc.save(buf)
    sid = workflow.intake(db,"study",[("test.docx",buf.getvalue())])
    def current():
        return workflow.snapshot(db,sid) | dict(coverage=[],standards=standards.profile(db,sid))
    yield db,sid,current
    db.close()


def test_rejections(batch):
    db,sid,current = batch
    old = current()
    with pytest.raises(ValueError):
        freeze.freeze(db,sid,old,"dm","pending")
    p = next(iter(storage.load(db,sid).points.values()))
    workflow.decide(db,sid,p,p,"dm","ok")
    for invalid in (old,current() | dict(coverage=[{"severity":"ERROR"}]),
                    current() | dict(standards={"bad":True})):
        with pytest.raises(ValueError):
            freeze.freeze(db,sid,invalid,"dm","test")
    with pytest.raises(ValueError):
        freeze.freeze(db,sid,current(),"","test")
    assert not freeze.events(db,sid)


def test_locked_legacy_and_history(batch):
    db,sid,current = batch
    p = next(iter(storage.load(db,sid).points.values()))
    workflow.decide(db,sid,p,p,"dm","yes")
    first = current()
    assert freeze.freeze(db,sid,first,"dm","ok")==1
    p = next(iter(storage.load(db,sid).points.values()))
    with pytest.raises(sqlite3.IntegrityError):
        storage.edit(db,sid,p,"dm","revise",FIELD="mass")
    with pytest.raises(sqlite3.IntegrityError), db:
        db.execute("UPDATE registry_event SET reason='tamper'")
    assert freeze.locked(db,sid)
    freeze.unlock(db,sid,"dm","change")
    assert not freeze.locked(db,sid)
    storage.edit(db,sid,p,"dm","change",FIELD="mass")
    assert freeze.freeze(db,sid,current(),"dm","done")==2
    assert freeze.versions(db,sid)==[1,2]
    assert freeze.read(db,sid,1)==first
    assert freeze.read(db,sid,2)["rows"][0]["FIELD"]=="mass"
    assert len(freeze.events(db,sid))==3
