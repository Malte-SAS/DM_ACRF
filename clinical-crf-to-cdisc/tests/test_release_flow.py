from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from streamlit.testing.v1 import AppTest

from crf import storage, freeze, standards
from crf.coverage import check_coverage
from crf.workflow import snapshot, intake, decide
from crf.review_bundle import review_bundle


def fixture():
    d = Document()
    d.add_paragraph("体重：___ kg")
    raw = BytesIO()
    d.save(raw)
    return [("模拟.docx",raw.getvalue())]


def test_release_package():
    files = fixture()
    with closing(storage.connect(":memory:")) as db:
        freeze.init(db)
        standards.init(db)
        sid = intake(db,"trial",files)
        p = next(iter(storage.load(db,sid).points.values()))
        decide(db,sid,p,p,"DM","对照原文")
        data = snapshot(db,sid)
        data["standards"] = standards.profile(db,sid)
        data["coverage"] = check_coverage(data,files)
        v = freeze.freeze(db,sid,data,"DM","核查完毕")
        saved = freeze.read(db,sid,v)
        freeze.unlock(db,sid,"DM","修订")
        current = next(iter(storage.load(db,sid).points.values()))
        storage.edit(db,sid,current,"DM","更新",FIELD="新名称",REVIEW_STATUS="PENDING")
        assert freeze.read(db,sid,v)==saved
        with ZipFile(BytesIO(review_bundle(saved))) as package:
            manifest = json.loads(package.read("Manifest.json"))
            assert len(manifest["sha256"])==4
            for name,expected in manifest["sha256"].items():
                assert sha256(package.read(name)).hexdigest()==expected
            assert json.loads(package.read("Registry.json"))==saved
            from openpyxl import load_workbook
            wb = load_workbook(BytesIO(package.read("Registry.xlsx")))
            assert {"独立覆盖核查","标准登记"} <= set(wb.sheetnames)
            assert wb["逻辑数据点"]["B2"].value == "体重"
            assert saved["rows"][0]["FIELD"]=="体重"
            assert saved["rows"][0]["SOURCE_SHA256"]==sha256(files[0][1]).hexdigest()


def test_app_release(tmp_path,monkeypatch):
    connect = storage.connect
    monkeypatch.setattr(storage,"connect",lambda path:connect(tmp_path/"review.sqlite"))
    entry = Path(__file__).resolve().parents[2]/"registry_app.py"
    ui = AppTest.from_file(str(entry),default_timeout=45).run()

    def widget(kind,label):
        return next(w for w in ui.get(kind) if w.label==label)

    def click(label):
        widget("button",label).click().run()
        assert not ui.exception and not ui.error

    widget("text_input","研究编号").set_value("S")
    ui.file_uploader[0].upload(*fixture()[0]).run()
    click("导入或打开同一批次")
    widget("text_input","审核人").set_value("DM")
    widget("text_input","依据").set_value("原文")
    click("确认当前点独立并复核")
    for action in ["冻结当前版本","解锁并保留历史"]:
        widget("text_input","版本操作人").set_value("DM")
        widget("text_area","操作依据及 QC 复核结论").set_value("已核查")
        widget("checkbox","已对照原件并复核 QC 提示，了解该操作仅适用于采集层").check()
        click(action)
        assert widget("download_button","下载历史复核包") is not None
    assert widget("button","冻结当前版本") is not None


def test_ui_split_and_register(tmp_path,monkeypatch):
    connect = storage.connect
    dbpath = tmp_path/"split.sqlite"
    monkeypatch.setattr(storage,"connect",lambda path:connect(dbpath))
    entry = Path(__file__).resolve().parents[2]/"registry_app.py"
    d = Document()
    for n in (1,2):
        d.add_heading(f"访视{n}",1)
        d.add_paragraph("体重：___ kg")
    raw = BytesIO()
    d.save(raw)
    ui = AppTest.from_file(str(entry),default_timeout=45).run()

    def fill(label,value):
        next(w for w in ui.text_input if w.label==label).set_value(value)

    def click(label):
        next(w for w in ui.button if w.label==label).click().run()
        assert not ui.exception and not ui.error

    fill("研究编号","trial")
    ui.file_uploader[0].upload("模拟.docx",raw.getvalue()).run()
    click("导入或打开同一批次")
    fill("拆分人","tester")
    fill("拆分依据","独立评估")
    click("拆分并重新待审")
    fill("登记人","tester")
    fill("资料来源及登记依据","模拟资料，测试指纹登记")
    ui.file_uploader[1].upload("example.pdf",b"mock-document")
    click("登记标准资料")
    with closing(connect(dbpath)) as db:
        data = snapshot(db,1)
        assert data["pending"]==2 and len(data["points"])==2
        assert not check_coverage(data,[("模拟.docx",raw.getvalue())])
        assert sha256(b"mock-document").hexdigest() in json.dumps(standards.profile(db,1))



def test_reopen_locked_standard_guard(tmp_path):
    import pytest
    import sqlite3
    dbpath = tmp_path/"history.sqlite"
    files = fixture()
    with closing(storage.connect(dbpath)) as db:
        freeze.init(db)
        standards.init(db)
        sid = intake(db,"S",files)
        standards.register(db,sid,"SDTMIG","3.4","test.pdf",b"fixture","DM","test")
        p = next(iter(storage.load(db,sid).points.values()))
        decide(db,sid,p,p,"DM","verified")
        data = snapshot(db,sid)
        data.update(coverage=check_coverage(data,files),standards=standards.profile(db,sid))
        freeze.freeze(db,sid,data,"DM","test")
    with closing(storage.connect(dbpath)) as db:
        freeze.init(db)
        standards.init(db)
        assert intake(db,"S",files)==sid and freeze.locked(db,sid)
        with pytest.raises(ValueError):
            standards.register(db,sid,"CT","2025-01-01","ct.pdf",b"test","DM","test")
        with pytest.raises(sqlite3.IntegrityError), db:
            db.execute("UPDATE standard_source SET reason=''")
        assert freeze.read(db,sid,1)==data
