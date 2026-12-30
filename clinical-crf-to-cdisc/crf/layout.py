"""Interpret rectangular tables conservatively over the lossless block inventory."""
import hashlib
import re
from collections import defaultdict
from .models import Point
from .parser import parse, classify, MARK, UNIT
from .qc import report

VISIT = re.compile(r"(?:筛选|基线|治疗结束|随访|访视|第\d+[周天次]|screening|baseline|visit|week|day|follow[- ]?up|end of treatment|V\d)", re.I)
CONDITION = re.compile(r"^(?:如(?:果)?|若|if\s+)(?:为|选择)?\s*[“\"']?(?:是|否|yes|no)[”\"']?[，,:：\s]*", re.I)
CELL = re.compile(r"/w:tr(?:\[(\d+)\])?/w:tc(?:\[(\d+)\])?/w:p(?:\[\d+\])?$")
BLANK = re.compile(r"[\s_＿|./年月日:：\-YMD]*", re.I)


def grid(blocks):
    cells = defaultdict(dict)
    for b in blocks:
        match = CELL.search(b["location"])
        if not match or b["merge"]:
            return []
        i, j = (int(n or 1) for n in match.groups())
        if j in cells[i]:
            return []
        cells[i][j] = b
    widths = {len(row) for row in cells.values()}
    if len(widths) != 1 or len(cells) < 2:
        return []
    return [list(row.values()) for row in cells.values()]


def plan(rows):
    if not rows:
        return
    head = [b["text"] for b in rows[0]]
    units = [i for i,h in enumerate(head) if h.casefold() in ("单位","unit","units")]
    cols = [i for i in range(1,len(head)) if i not in units]
    if not cols or len(units)>1:
        return
    if head[0].casefold() in ("序号","编号","记录号","no.","no","#","record"):
        layout = "REPEAT"
    elif len(cols)>=2 and all(VISIT.match(head[i]) for i in cols):
        layout = "MATRIX"
    elif len(cols)==1 and head[cols[0]].casefold() in ("结果","检查结果","测量值","值","result","value","response"):
        layout = "RESULT"
    else:
        return
    planned = []
    for row in rows[1:]:
        unit = row[units[0]]["text"] if units else ""
        for col in cols:
            label = rows[0][col] if layout=="REPEAT" else row[0]
            visit = head[col] if layout=="MATRIX" else ""
            value = row[col]["text"]
            if not (label["text"] and (BLANK.fullmatch(value) or re.search(MARK,value))):
                return
            assigned = unit
            if layout=="REPEAT" and unit:
                if col+1!=units[0] or re.search(r"日期|时间|date|time",head[col],re.I):
                    assigned = ""
            planned.append((layout, row, col, label, visit, assigned))
    yield from planned


def register(r, base, block, label, prompt, layout, unit="", visit="", **context):
    field, kind, options, inferred = classify(label+"："+prompt)
    field = re.sub(r"\s*\((?:single|multiple) choice\)", "", field, flags=re.I)
    unit = unit or inferred
    if kind not in ("SINGLE","MULTIPLE"):
        if re.search(r"\bdate\b", field, re.I):
            kind = "DATE"
        elif kind!="DATE" and (unit or re.search(r"\b(weight|height|age)\b",field,re.I)):
            kind = "NUMBER"
    if kind=="DATE":
        unit = ""
    if re.search(r"single choice|select one|单选",prompt,re.I):
        kind = "SINGLE"
    path = block["location"]
    signature = (r.study,base.FORM,base.SECTION,field.casefold(),kind,options,unit,
                 context.get("CONDITION",""), context.get("PARENT_DP_ID",""), path if not field else "")
    key = "DP_"+hashlib.sha256(repr(signature).encode()).hexdigest()[:20]
    r.points.setdefault(key,Point(DP_ID=key,FIELD=field,RESPONSE_TYPE=kind,
                                  RESPONSE_OPTIONS=options,UNIT=unit))
    o = base.model_copy(update=dict(DP_ID=key,SOURCE_FIELD=field,SOURCE_PROMPT=prompt,
        LOCATION=path,SOURCE_PAGE=block["page"],VISIT=visit or base.VISIT))
    if visit:
        o.FORM_ID += "_"+block["table"]+"_"+str(context["SOURCE_COLUMN"])
        o.SECTION_ID = o.FORM_ID+"_"+base.SECTION_ID
    block["context"] = dict(LAYOUT_TYPE=layout,PARSE_CONFIDENCE="LOW" if
        kind=="UNKNOWN" or not field or context.get("CONDITION") else "MEDIUM", **context)
    return o


def interpret(data, filename, study):
    r = parse(data,filename,study)
    old = {o.LOCATION:o for o in r.occurrences}
    r.occurrences = []
    r.points = {}
    tables = defaultdict(list)
    for b in r.blocks:
        if b["table"] and "text" in b:
            tables[b["table"]].append(b)
    done = set()
    previous = pending = None
    linked = set()
    for index,b in enumerate(r.blocks):
        path, table = b["location"], b["table"]
        if b["type"]=="table":
            previous = pending = None
            blocks = tables[table]
            rows = grid(blocks)
            specs = list(plan(rows))
            # Commit only complete tables. A partial plan must retain all candidates.
            if specs and len(specs)==(len(rows)-1)*len({x[2] for x in specs}) and not any(
                x["type"]=="table" and x["location"].startswith(path+"/") for x in r.blocks):
                base = next((old[c["location"]] for c in blocks if c["location"] in old),None)
                if base:
                    done.add(table)
                    r.issues = [q for q in r.issues if not(q["location"]==path and q["code"]=="UNKNOWN_TABLE")]
                    for layout,row,col,label,visit,unit in specs:
                        repeat = layout=="REPEAT"
                        if repeat and col==specs[0][2] and any(
                            h["text"].casefold() in ("单位","unit","units") for h in rows[0]):
                            r.issues.append(dict(code="UNIT_LINK_REVIEW",location=row[0]["location"]))
                        i = int(CELL.search(row[col]["location"])[1] or 1)
                        o = register(r,base,row[col],label["text"],row[col]["text"],layout,
                            unit,visit,SOURCE_ROW=i,SOURCE_COLUMN=col+1,
                            LABEL_LOCATION=label["location"],HEADER_LOCATION=rows[0][col]["location"],
                            REPEAT_GROUP_ID=table if repeat else "",
                            RECORD_INDEX=(row[0]["text"] or str(i-1)) if repeat else "")
                        r.occurrences.append(o)
            if table not in done:
                r.issues.append(dict(code="TABLE_REVIEW",location=path))
            continue
        if path in linked:
            continue
        if table in done:
            continue
        if path not in old:
            if b["text"]:
                previous = pending = None
            continue
        base = old[path]
        prompt = base.SOURCE_PROMPT
        extra = {}
        if not table:
            match = CONDITION.match(prompt)
            if match or pending:
                parent = previous if match else pending[0]
                condition = match[0] if match else pending[1]
                extra = dict(CONDITION=condition, PARENT_DP_ID=parent.DP_ID if parent else "",
                             PARENT_LOCATION=parent.LOCATION if parent else "")
                r.issues.append(dict(code="CONDITION_REVIEW",location=path))
                if match and re.fullmatch(r"(?:请填写|请说明|please specify)?[：:\s]*",prompt[match.end():],re.I):
                    pending = (parent,condition,path)
                    r.issues.append(dict(code="UNRESOLVED_INSTRUCTION",location=path))
                    b["instruction"] = True
                    continue
                if match:
                    prompt = prompt[match.end():]
                if pending and not match:
                    extra["INSTRUCTION_LOCATION"] = pending[2]
                    r.issues = [q for q in r.issues if not (
                        q["code"]=="UNRESOLVED_INSTRUCTION" and q["location"]==pending[2])]
                pending = None
        if not table and prompt.endswith(("？","?",":","：")):
            for following in r.blocks[index+1:index+9]:
                if following["table"] or not re.match(MARK, following.get("text","")):
                    break
                linked.add(following["location"])
                b.setdefault("linked",[]).append(following["location"])
                prompt += " "+following["text"]
                base.SOURCE_PROMPT += " "+following["text"]
        label = re.split(MARK+r"|[:：|_＿?？]",prompt)[0].strip()
        o = register(r,base,b,label,base.SOURCE_PROMPT,"UNRESOLVED_TABLE" if table else "PARAGRAPH",**extra)
        if table or not label:
            b["context"]["PARSE_CONFIDENCE"] = "LOW"
        r.occurrences.append(o)
        previous = o if not table else None
    return r


def detail(r):
    contexts = {b["location"]:b.get("context",{}) for b in r.blocks}
    return [row | contexts.get(row["LOCATION"],{}) for row in r.rows()]


def audit(r):
    issues = report(r)
    paths = {b["location"] for b in r.blocks}
    covered = {o.LOCATION for o in r.occurrences}
    for block in r.blocks:
        covered.update(block.get("linked", []))
    for b in r.blocks:
        if (b.get("text") and not b["table"] and b["location"] not in covered
                and not b.get("instruction") and re.search(MARK+r"|[_＿？?]",b["text"])):
            issues.append(dict(code="UNASSIGNED_PROMPT",location=b["location"]))
    for row in detail(r):
        for key in ("LABEL_LOCATION","HEADER_LOCATION","PARENT_LOCATION","INSTRUCTION_LOCATION"):
            if row.get(key) and row[key] not in paths:
                issues.append(dict(code="BROKEN_CONTEXT",location=row["LOCATION"]))
        if row.get("CONDITION") and not row.get("PARENT_DP_ID"):
            issues.append(dict(code="MISSING_PARENT",location=row["LOCATION"]))
    return issues




