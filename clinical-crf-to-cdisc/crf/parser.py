import re
import hashlib
from io import BytesIO
from docx import Document
from docx.oxml.ns import qn
from .models import Registry, Point, Occurrence

MARK = r"[○◯●◎□☐☑■√]"
UNIT = r"(?<![a-zA-Z])(?:mmHg|mmol/L|mg/dL|kg/m²|kg|cm|mm|mg|mL|℃|°C|岁|%)(?![a-zA-Z])"


def classify(raw):
    marks = re.findall(MARK, raw)
    parts = re.split(MARK, raw)
    opts = [s.strip(" ，,；;|") for s in parts[1:]]
    unit = re.search(UNIT, raw, re.I)
    field = re.split(r"[:：|_＿]|[?？]", parts[0])[0].strip()
    field = re.sub(r"[（(]\s*("+UNIT+r"|单选|多选)\s*[）)]", "", field).strip()
    if marks:
        kind = "SINGLE" if "单选" in raw or marks[0] in "○◯●◎" else "MULTIPLE"
        if "多选" in raw:
            kind = "MULTIPLE"
    elif re.search("日期|年月日|YYYY|年.*月.*日", raw, re.I):
        kind = "DATE"
    elif unit or re.search("年龄|身高|体重|数值|数量", raw):
        kind = "NUMBER"
    elif re.search("名称|姓名|备注|描述|说明|文本", raw):
        kind = "TEXT"
    else:
        kind = "UNKNOWN"
    return field, kind, opts, unit[0] if unit else ""


def parse(data: bytes, filename: str, study: str):
    doc = Document(BytesIO(data))
    r = Registry(study=study, filename=filename, sha256=hashlib.sha256(data).hexdigest())
    styles = {s.style_id: s.name or "" for s in doc.styles}
    form, section, visit = "默认表单", "默认章节", ""
    f = s = page = 1
    tables = {}
    counts = {}
    consumed = set()
    for node in doc.element.body.iter():
        path = node.getroottree().getpath(node)
        if node.tag in map(qn, ["w:drawing", "w:object", "w:altChunk", "w:sdt", "w:pict", "w:sym"]):
            r.issues.append(dict(code="CHECK_XML", location=path))
        if node.tag == qn("w:tbl"):
            tables[path] = "T"+str(len(tables)+1)
            counts[path] = 0
            r.blocks.append(dict(location=path, table=tables[path], type="table"))
        if node.tag != qn("w:p"):
            continue
        def own(n):
            return next(n.iterancestors(qn("w:p")), None) is node
        raw = "".join(n.text or "" if n.tag == qn("w:t") else " "
                      for n in node.iter() if n.tag in (qn("w:t"), qn("w:tab"), qn("w:br"))
                      and own(n)).strip()
        table = next(node.iterancestors(qn("w:tbl")), None)
        tp = table.getroottree().getpath(table) if table is not None else ""
        cell = next(node.iterancestors(qn("w:tc")), None)
        merge = {}
        if cell is not None:
            for key in ("gridSpan", "vMerge", "hMerge"):
                val = cell.find("w:tcPr/w:"+key, node.nsmap)
                if val is not None:
                    merge[key] = val.get(qn("w:val"), "continue")
        breaks = sum(own(n) and (n.tag == qn("w:lastRenderedPageBreak") or
                     n.tag == qn("w:br") and n.get(qn("w:type")) == "page")
                     for n in node.iter())
        if node.find("w:pPr/w:pageBreakBefore", node.nsmap) is not None:
            page += 1
        start = page
        page += breaks
        block = dict(location=path, text=raw, page=start, table=tables.get(tp,""),
                     merge=merge, type="textbox" if "txbxContent" in path else "paragraph")
        r.blocks.append(block)
        if node in consumed:
            continue
        if cell is not None and raw and cell.getparent().tag == qn("w:tr"):
            cells = cell.getparent().findall(qn("w:tc"))
            if cells[0] is cell and len(cells)>1 and all(
                len(list(c.iter(qn("w:p"))))==1 for c in cells):
                others = [next(c.iter(qn("w:p"))) for c in cells[1:]]
                values = ["".join(t.text or "" for t in p.iter(qn("w:t"))).strip() for p in others]
                if all(not v or re.match(MARK+r"|[_＿]|YYYY",v) or re.fullmatch(UNIT,v,re.I)
                       for v in values):
                    raw += " | " + " ".join(values)
                    consumed.update(others)
                    block["linked"] = [p.getroottree().getpath(p) for p in others]
        if not raw and (cell is None or merge.get("vMerge") == "continue"):
            continue
        if table is None:
            style = styles.get(node.style, "").lower()
            if re.fullmatch(r"(?:访视|Visit)\s*[\d一二三四五六七八九十]+.*|筛选期|基线期", raw, re.I):
                visit = raw
                f += 1
                continue
            if style in ("heading 1", "标题 1") or raw.startswith(("表单：","表单:")):
                form, section = raw, "默认章节"
                f += 1
                continue
            if style.startswith(("heading ", "标题 ")) or raw.startswith(("章节：","章节:")):
                section = raw
                s += 1
                continue
        else:
            counts[tp] += bool(raw)
        field, kind, opts, unit = classify(raw)
        signature = (study, section, field.casefold(), kind, opts, unit, "" if field else path)
        key = "DP_"+hashlib.sha256(repr(signature).encode()).hexdigest()[:20]
        r.points.setdefault(key, Point(DP_ID=key, FIELD=field, RESPONSE_TYPE=kind,
                                       RESPONSE_OPTIONS=opts, UNIT=unit))
        r.occurrences.append(Occurrence(DP_ID=key, FORM_ID=f"F{f}", SECTION_ID=f"F{f}S{s}",
            FORM=form, SECTION=section, VISIT=visit, SOURCE_FILE=filename, SOURCE_PAGE=start,
            SOURCE_TABLE=tables.get(tp,""), SOURCE_FIELD=field, SOURCE_PROMPT=raw, LOCATION=path))
    for path, count in counts.items():
        if not count or not any(o.SOURCE_TABLE == tables[path] and
                                r.points[o.DP_ID].RESPONSE_TYPE != "UNKNOWN" for o in r.occurrences):
            r.issues.append(dict(code="UNKNOWN_TABLE", location=path))
    return r
