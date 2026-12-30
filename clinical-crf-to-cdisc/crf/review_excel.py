"""In-memory XLSX serialization of an existing review snapshot, with no write-back."""
from io import BytesIO
import json
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _scalar(value):
    if isinstance(value, (list, dict, tuple)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, str) and re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", value):
        return "JSON " + json.dumps(value, ensure_ascii=True)
    return value


def workbook(data: dict) -> bytes:
    """Produce a filterable review copy. No source strings become formulas or links."""
    book = Workbook()
    book.remove(book.active)
    parts = []
    heading = PatternFill("solid", fgColor="164361")
    stripe = PatternFill("solid", fgColor="EDF6F7")
    attention = PatternFill("solid", fgColor="FFF1CC")
    title = Font(name="Microsoft YaHei", size=10, color="FFFFFF", bold=True)
    body = Font(name="Microsoft YaHei", size=10, color="17324B")
    wrap = Alignment(vertical="center", wrap_text=True)

    def sheet(name, columns, rows):
        records = list(rows)
        keys = list(dict.fromkeys(columns.split()+[key for row in records for key in row]))
        ws = book.create_sheet(name)
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.sheet_properties.tabColor = "167C80"
        ws.freeze_panes = "B2"
        ws.print_title_rows = "1:1"
        for col, key in enumerate(keys, 1):
            width = max(19, len(key)+5)
            if key in ("内容","分段内容","LOCATION","SOURCE_XPATH","SOURCE_PROMPT","prior","current","text","sha256"):
                width = 65
            elif key in ("DP_ID","SOURCE_FILE","source_file","FIELD","FORM","reason","RESPONSE_OPTIONS","SOURCE_DP_ID"):
                width = 35
            ws.column_dimensions[get_column_letter(col)].width = width
        for i,row in enumerate([dict(zip(keys,keys)),*records],1):
            ws.row_dimensions[i].height = 30
            for j,key in enumerate(keys,1):
                value = _scalar(row.get(key))
                c = ws.cell(i,j)
                if isinstance(value,str) and len(value.encode("utf-16-le"))>65534:
                    ref = f"{name}!{c.coordinate}"
                    for start in range(0,len(value),16000):
                        parts.append({"原位置":ref,"序号":start//16000+1,"分段内容":value[start:start+16000]})
                    value = f"详见长文本 {ref}"
                c.value = value
                if isinstance(value,str):
                    c.data_type = "s"
                    if i>1:
                        width = ws.column_dimensions[c.column_letter].width
                        lines = sum(len(s.encode("utf-8"))//int(width-3)+1 for s in value.split("\n"))
                        ws.row_dimensions[i].height = max(ws.row_dimensions[i].height,min(180,lines*18))
                c.font = title if i==1 else body
                c.alignment = wrap
                if i==1:
                    c.fill = heading
                elif key in ("REVIEW_STATUS","PARSE_CONFIDENCE") and value in ("PENDING","LOW"):
                    c.fill = attention
                elif i%2==0:
                    c.fill = stripe
        ws.auto_filter.ref = ws.dimensions

    summary = [
        ("研究编号",data.get("study")),("批次",data.get("batch")),
        ("用途","仅供采集复核。请在系统内记录审核意见，工作簿修改不会回写。"),
        ("逻辑点数",len(data.get("points",{}))),("采集次数",len(data.get("rows",[]))),
        ("待审点数",data.get("pending")),("标准配置",data.get("versions")),
        ("追溯","按 SOURCE_FILE 和 SOURCE_XPATH 核对原文。页码为估算值。"),
        ("长文本","超出单元格限制的内容按原位置与序号拼接。非法 XML 控制字符以 JSON 转义。")]
    known = {"study","batch","points","rows","pending","versions","sources","blocks",
             "qc","history","provisional","source_ids","candidates"}
    summary.extend((k,v) for k,v in data.items() if k not in known)
    sheet("复核概览","项目 内容",({"项目":k,"内容":v} for k,v in summary))
    sheet("逻辑数据点","DP_ID FIELD REVIEW_STATUS RESPONSE_TYPE UNIT RESPONSE_OPTIONS REVISION",
          data.get("points",{}).values())
    sheet("采集明细","DP_ID FIELD SOURCE_FILE FORM VISIT SOURCE_FIELD SOURCE_PROMPT SOURCE_XPATH",
          data.get("rows",[]))
    sheet("同名候选","字段 DP_ID",({"字段":k,"DP_ID":v} for k,ids in data.get("candidates",{}).items() for v in ids))
    sheet("来源定义","SOURCE_DP_ID 当前逻辑点 FIELD REVIEW_STATUS",
          (dict(p,SOURCE_DP_ID=k,当前逻辑点=data.get("source_ids",{}).get(k,k))
           for k,p in data.get("provisional",{}).items()))
    sheet("解析核查","code location dp",data.get("qc",[]))
    sheet("修订历史","dp revision actor reason created prior current",data.get("history",[]))
    sheet("文件清单","source_file sha256 document",data.get("sources",[]))
    sheet("原文块","source_file xpath text type",data.get("blocks",[]))
    if "coverage" in data:
        sheet("独立覆盖核查","severity code location", data["coverage"])
    if "standards" in data:
        sheet("标准登记","项目 内容", [{"项目":k,"内容":v} for k,v in data["standards"].items()])
    if parts:
        sheet("长文本","原位置 序号 分段内容",parts)
    out = BytesIO()
    book.save(out)
    return out.getvalue()

