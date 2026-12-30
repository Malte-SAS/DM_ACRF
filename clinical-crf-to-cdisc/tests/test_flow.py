from io import BytesIO
from types import SimpleNamespace
from docx import Document
from docx.oxml import OxmlElement
import pytest
from crf.parser import parse
from crf.models import Mapping, Versions
from crf.storage import connect,save,load,edit
from crf.qc import report
from crf.interfaces import check_stage


@pytest.fixture
def reg(tmp_path):
    d = Document()
    for i in (1,2):
        d.add_heading(f"访视{i}",1)
        d.add_heading("体检",1)
        d.add_heading("测量",2)
        d.add_paragraph("体重：___ kg")
        if i==1:
            d.add_page_break()
    t = d.add_table(3,2)
    t.cell(0,0).text="选择"
    t.cell(0,1).text="○是 ○否"
    t.cell(1,0).merge(t.cell(1,1)).text="症状 □甲 □乙"
    t.cell(2,0).add_table(1,1).cell(0,0).text="日期：YYYY"
    d.add_table(1,1)
    d.add_paragraph("不明项目")
    d.add_paragraph("：□甲 □")
    box = OxmlElement("w:txbxContent")
    box.append(d.add_paragraph("备注：___")._p)
    d.add_paragraph()._p.append(box)
    path = tmp_path/"模拟.docx"
    d.save(path)
    data = path.read_bytes()
    r = parse(data,path.name,"研究")
    assert data == path.read_bytes()
    return r


def test_visits(reg):
    a,b = reg.occurrences[:2]
    assert a.DP_ID==b.DP_ID and a.VISIT!=b.VISIT and b.SOURCE_PAGE==2
    assert reg.points[a.DP_ID].UNIT=="kg" and a.SECTION=="测量"


def test_tables(reg):
    pts = {p.FIELD:p for p in reg.points.values()}
    assert pts["选择"].RESPONSE_OPTIONS==["是","否"]
    assert pts["症状"].RESPONSE_TYPE=="MULTIPLE"
    assert pts["日期"].RESPONSE_TYPE=="DATE"
    assert any(b.get("merge",{}).get("gridSpan")=="2" for b in reg.blocks)


def test_box(reg):
    assert any("txbxContent" in o.LOCATION and o.SOURCE_FIELD=="备注" for o in reg.occurrences)


def test_qc(reg):
    reg.occurrences[0].LOCATION="bad"
    assert {"TRACE_MISSING","UNKNOWN_TABLE","EMPTY_FIELD","DUPLICATE","OPTIONS_INCOMPLETE",
            "UNKNOWN_TYPE"} <= {q["code"] for q in report(reg)}


def test_history(reg):
    db = connect(":memory:")
    sid = save(db,reg)
    p = next(iter(reg.points.values()))
    edit(db,sid,p,"test","修正",FIELD="体重值")
    with pytest.raises(ValueError):
        edit(db,sid,p,"test","冲突",FIELD="其他")
    assert load(db,save(db,reg)).points[p.DP_ID].FIELD=="体重值"
    assert db.execute("SELECT count(*) FROM review_history").fetchone()==(1,)


def test_versions(reg):
    p = next(iter(reg.points.values()))
    for _ in range(2):
        p.mappings.append(Mapping(STANDARD="CDASHIG",VERSION="2.3",DOMAIN="",VARIABLE="",
                                  MAPPING_TYPE="TEST",MAPPING_RATIONALE="仅测试空占位"))
    db = connect(":memory:")
    assert next(load(db,save(db,reg)).rows())["CDASH_VARIABLE"]==["",""]
    with pytest.raises(ValueError):
        check_stage(SimpleNamespace(target="SDTM_ACRF",versions=Versions()),reg)
    reg.versions.CDASHIG="other"
    with pytest.raises(ValueError):
        list(reg.rows())


def test_ui(reg,tmp_path):
    from streamlit.testing.v1 import AppTest
    db = connect(tmp_path/"demo.db")
    save(db,reg)
    db.close()
    at = AppTest.from_string(f"from app import show,connect\nshow(connect({str(tmp_path/'demo.db')!r}),1)").run(timeout=30)
    assert not at.exception and len(at.dataframe)>=4
