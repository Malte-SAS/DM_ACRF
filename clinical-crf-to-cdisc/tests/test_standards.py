import json
import hashlib
import pytest
from crf import standards, storage


@pytest.fixture
def db():
    connection = storage.connect(":memory:")
    standards.init(connection)
    with connection:
        connection.execute("INSERT INTO study(id,config) VALUES(1,'{}'),(2,'{}')")
    yield connection
    connection.close()


def test_source_history(db):
    for d in ("2025-01-01","2026-01-01"):
        standards.register(db,1,"CT",d,"folder/a.xlsx",d.encode(),"dm","update")
    profile = json.loads(json.dumps(standards.profile(db,1)))
    assert len(profile["history"])==2
    current = profile["current"]["CT"]
    assert current["version"]==d and current["filename"]=="a.xlsx"
    assert current["sha256"]==hashlib.sha256(d.encode()).hexdigest()
    assert not standards.profile(db,2)["history"]
    assert not db.in_transaction


def test_version_guards(db):
    standards.register(db,1,"SDTMIG","3.4","a",b"doc","dm","audit")
    for name,version in [("SDTMIG","3.3"),("FDA","2025-02-29"),("CT","20250101"),
                         ("CDASHIG","2.3"),("UNKNOWN","1")]:
        with pytest.raises(ValueError):
            standards.register(db,1,name,version,"a",b"doc","dm","audit")
    assert len(standards.profile(db,1)["history"])==1


def test_lock(db,monkeypatch):
    from types import SimpleNamespace
    import sys, crf
    module = SimpleNamespace(locked=lambda db,sid:db.in_transaction)
    monkeypatch.setitem(sys.modules,"crf.freeze",module)
    monkeypatch.setattr(crf,"freeze",module,raising=False)
    db.execute("CREATE TABLE registry_event(id INTEGER)")
    with pytest.raises(ValueError,match="冻结"):
        standards.register(db,1,"CDASHIG","2.3","a",b"doc","dm","audit")
    assert not standards.profile(db,1)["history"]
