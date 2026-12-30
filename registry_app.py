"""Single Phase 1 entry point. Original DOCX files remain in upload memory."""
from contextlib import closing
from pathlib import Path
import sqlite3

import streamlit as st
from crf.storage import connect
from crf.workflow import intake, snapshot
from crf.models import Point
from crf.coverage import check_coverage
from crf.review_excel import workbook
from crf.review_bundle import review_bundle
from crf.split import split_occurrence
from crf import freeze, standards
from study_review import review


def split_panel(db, sid, data):
    with st.expander("拆分一次采集"):
        counts = {}
        for row in data["rows"]:
            key = row["DP_ID"]
            counts[key] = counts.get(key,0)+1
        linked = {v for k,v in data["source_ids"].items() if k!=v}
        available = {row["LOCATION"]:row for row in data["rows"]
                     if counts[row["DP_ID"]]>1 and row["DP_ID"] not in linked}
        if not available:
            st.info("可拆分同一逻辑点下的多次采集。已归并的点请先解除归并。")
            return
        choices = {" · ".join([row["SOURCE_FILE"],row["FORM"],row["VISIT"],
                              row["FIELD"],location]):location for location,row in available.items()}
        location = choices[st.selectbox("选择要独立的采集场景",list(choices))]
        row = available[location]
        point = Point(**data["points"][row["DP_ID"]])
        st.json(row,expanded=False)
        with st.form(f"split-{sid}-{location}-{point.REVISION}"):
            actor = st.text_input("拆分人")
            reason = st.text_input("拆分依据")
            if st.form_submit_button("拆分并重新待审"):
                split_occurrence(db,sid,location,point,actor,reason)
                st.rerun()


def version_panel(db,sid,data,is_locked):
    st.subheader("版本记录")
    options = freeze.versions(db,sid)
    if options:
        version = st.selectbox("历史版本",sorted(options,reverse=True))
        released = freeze.read(db,sid,version)
        st.download_button("下载历史复核包", review_bundle(released),
                           f'{released["batch"][:12]}-v{version}.zip',"application/zip")
        st.dataframe(freeze.events(db,sid))
    with st.form(f"version-{sid}-{len(options)}-{is_locked}"):
        actor = st.text_input("版本操作人")
        reason = st.text_area("操作依据及 QC 复核结论")
        confirmed = st.checkbox("已对照原件并复核 QC 提示，了解该操作仅适用于采集层")
        if st.form_submit_button("解锁并保留历史" if is_locked else "冻结当前版本"):
            if not confirmed:
                raise ValueError("请先完成原件和 QC 复核")
            if is_locked:
                freeze.unlock(db,sid,actor,reason)
            else:
                freeze.freeze(db,sid,data,actor,reason)
            st.rerun()


def process(db,sid,files):
    is_locked = freeze.locked(db,sid)
    if is_locked:
        st.success("当前批次已冻结。解锁后才能修改，已有版本将保留。")
        data = freeze.read(db,sid,max(freeze.versions(db,sid)))
        st.dataframe(data["rows"])
        st.json(data["standards"],expanded=False)
    else:
        data = snapshot(db,sid)
        data["coverage"] = check_coverage(data,files)
        data["standards"] = standards.profile(db,sid)
        review(db,sid)
        split_panel(db,sid,data)
        with st.expander("标准版本与来源登记"):
            standards_panel(db,sid,data["standards"])
        st.download_button("下载工作版 Excel",workbook(data),
                           f'{data["batch"][:12]}-review.xlsx',
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.subheader("独立覆盖核查")
    st.caption("对照上传的 DOCX 检查来源和覆盖情况。页码为估计值。")
    if data["coverage"]:
        st.dataframe(data["coverage"])
    else:
        st.write("本次规则未发现异常，仍需人工核对。")
    if is_locked:
        st.dataframe(data["qc"])
    version_panel(db,sid,data,is_locked)


def main():
    st.set_page_config(page_title="CRF Registry",layout="wide")
    st.title("CRF 采集复核与版本管理")
    study = st.text_input("研究编号").strip()
    uploads = st.file_uploader("同一研究的空白 Word 文件",type=["docx"],accept_multiple_files=True)
    if not study or not uploads:
        return
    files = [(f.name,f.getvalue()) for f in uploads]
    selection = (study,[f.file_id for f in uploads])
    with closing(connect(Path(__file__).with_name("study-review.sqlite"))) as db:
        freeze.init(db)
        standards.init(db)
        try:
            if st.button("导入或打开同一批次"):
                st.session_state.pop("current_registry",None)
                st.session_state.current_registry = selection,intake(db,study,files)
            current = st.session_state.get("current_registry")
            if current and current[0]==selection:
                process(db,current[1],files)
        except (ValueError,sqlite3.IntegrityError) as exc:
            st.error(str(exc))

def standards_panel(db,sid,profile):
    st.caption("只登记本地资料的版本和来源指纹。登记不代表内容已核实，不执行标准匹配。")
    st.json(profile,expanded=False)
    standard = st.selectbox("标准",["CDASHIG","SDTMIG","CT","FDA"])
    with st.form(f"register-{sid}-{standard}"):
        version = st.text_input("版本或发布日期（CT、FDA 用 YYYY-MM-DD）",
                                {"CDASHIG":"2.3","SDTMIG":"3.4"}.get(standard,""))
        source = st.file_uploader("标准资料（仅计算文件指纹）",key=f"source-{sid}-{standard}")
        actor = st.text_input("登记人")
        reason = st.text_input("资料来源及登记依据")
        if st.form_submit_button("登记标准资料"):
            if source is None:
                raise ValueError("请选择标准资料")
            standards.register(db,sid,standard,version,source.name,source.getvalue(),actor,reason)
            st.rerun()


if __name__=="__main__":
    main()
