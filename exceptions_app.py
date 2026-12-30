"""Registry UI for exception-based review."""
from contextlib import closing
from pathlib import Path
import sqlite3
import streamlit as st
from crf import freeze, standards
from crf.auto_review import screen,queue
from crf.models import Point
from crf.storage import connect
from crf.workflow import intake,decide
from crf.review_excel import workbook
from registry_app import process,split_panel,standards_panel,version_panel
from study_review import review


def exceptions(db,sid,files):
    if freeze.locked(db,sid):
        process(db,sid,files)
        return
    data,why = screen(db,sid,files)
    data["standards"] = standards.profile(db,sid)
    summary = queue(data,why)
    pending = [x for x in summary if x["状态"]=="需人工"]
    for col,label in zip(st.columns(3),["需人工","规则通过","人工已审"]):
        col.metric(label,sum(x["状态"]==label for x in summary))
    st.caption("仅复核例外。规则通过记录在审核历史中，操作人为 SYSTEM:CRF_RULES_V1。")
    if pending:
        st.dataframe(pending,hide_index=True)
    else:
        st.success("没有待审数据点。冻结前请查看批次 QC。")
    all_points = st.checkbox("查看全部记录、修订或解除归并",key=f"all-{sid}")
    if all_points:
        st.dataframe(summary,hide_index=True)
        review(db,sid)
    elif pending:
        points = data["points"]
        labels = {r["DP_ID"]:r["SOURCE_FILE"]+" · "+r["FORM"]+" · "+r["FIELD"]+" · "+r["DP_ID"]
                  for r in data["rows"]}
        lookup = {labels[x["DP_ID"]]:x["DP_ID"] for x in pending}
        k = lookup[st.selectbox("待审例外",list(lookup))]
        selected = [r for r in data["rows"] if r["DP_ID"]==k]
        st.write("待审原因",why.get(k,[]))
        st.dataframe(selected,column_order=["SOURCE_FILE","FORM","VISIT","SOURCE_FIELD","SOURCE_PROMPT",
            "RESPONSE_TYPE","RESPONSE_OPTIONS","UNIT","SOURCE_XPATH"],hide_index=True)
        targets = [key for key in points if key!=k and
                   any(key in group and k in group for group in data["candidates"].values())]
        choices = {"保留为独立数据点":k,**{labels[x]:x for x in targets}}
        target = choices[st.selectbox("处理方式或归并目标",list(choices),key=f"merge-{sid}-{k}")]
        if target!=k:
            st.warning("归并后目标点将重新待审，请核对以下目标记录。")
            st.dataframe([r for r in data["rows"] if r["DP_ID"]==target])
        with st.form(f"manual-{sid}-{k}-{points[k]['REVISION']}-{target}-{points[target]['REVISION']}"):
            actor = st.text_input("审核人")
            reason = st.text_input("依据")
            if st.form_submit_button("确认独立并复核" if target==k else "确认归并"):
                decide(db,sid,Point(**points[k]),Point(**points[target]),actor,reason)
                st.rerun()
    split_panel(db,sid,data)
    with st.expander("标准版本与来源登记"):
        standards_panel(db,sid,data["standards"])
    st.download_button("下载工作版 Excel",workbook(data),f'{data["batch"][:12]}-review.xlsx',
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.subheader("批次 QC")
    st.caption("DUPLICATE 也包括计划内的多访视采集，页码为估算值。")
    st.dataframe(data["qc"])
    if data["coverage"]:
        st.dataframe(data["coverage"])
    else:
        st.write("独立覆盖核查未发现差异。")
    version_panel(db,sid,data,False)


def main():
    st.set_page_config(page_title="CRF 例外审核",layout="wide")
    st.title("CRF 例外审核")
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
            st.caption("打开批次将对尚未修订的待审点执行自动审核。已冻结批次只读。")
            if st.button("导入并筛选例外"):
                st.session_state.pop("active_exceptions",None)
                st.session_state.active_exceptions = selection,intake(db,study,files)
            active = st.session_state.get("active_exceptions")
            if active and active[0]==selection:
                exceptions(db,active[1],files)
        except (ValueError,sqlite3.IntegrityError) as exc:
            st.error(str(exc))


if __name__=="__main__":
    main()
