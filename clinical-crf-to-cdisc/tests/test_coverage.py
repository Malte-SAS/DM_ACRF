from io import BytesIO
from docx import Document
from crf.coverage import check_coverage
from crf.workflow import intake, snapshot
from crf.storage import connect


def sample():
    files = []
    for name in ["体重","身高"]:
        d = Document()
        t = d.add_table(2,3)
        for i,text in enumerate(["项目","Visit 1","Visit 2"]):
            t.cell(0,i).text = text
        t.cell(1,0).text = name
        t.cell(1,1).text = "___"
        buf = BytesIO()
        d.save(buf)
        files.append(("same.docx",buf.getvalue()))
    db = connect(":memory:")
    return snapshot(db,intake(db,"A",files)),files


def test_origin_and_manifest():
    data,files = sample()
    assert not check_coverage(data,files[::-1])
    assert "SOURCE_MISSING_OR_CHANGED" in {i["code"] for i in check_coverage(data,files[:1])}
    data["rows"][0]["SOURCE_SHA256"]="changed"
    assert "INVALID_ORIGIN" in {i["code"] for i in check_coverage(data,files)}


def test_lost_matrix_cell():
    data,files = sample()
    lost = data["rows"].pop()
    assert any(i["code"]=="MISSING_OCCURRENCE" and i["location"]==lost["LOCATION"]
               for i in check_coverage(data,files))
    block = next(b for b in data["blocks"] if b["location"]==lost["LOCATION"])
    block.pop("context")
    assert any(i["code"]=="UNACCOUNTED_INPUT" for i in check_coverage(data,files))


def test_raw_inventory():
    data,files = sample()
    data["blocks"].pop(0)
    next(b for b in data["blocks"] if b.get("text"))["text"]="changed"
    data["rows"].append(data["rows"][0])
    assert {"MISSING_BLOCK","BLOCK_TEXT_CHANGED","DUPLICATE_OCCURRENCE"} <= {
        i["code"] for i in check_coverage(data,files)}
