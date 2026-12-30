"""Local study-level CRF review."""
from contextlib import closing
import json
from pathlib import Path
import streamlit as st
import pandas as pd
from crf.storage import connect,edit
from crf.workflow import intake,snapshot,decide
from crf.models import Point


def review(db,sid):
    data = snapshot(db,sid)
    points = {k:Point(**p) for k,p in data["points"].items()}
    rows = data["rows"]
    st.caption("仅供 Phase 1 复核 · 页码为估算值 · 尚未执行标准匹配")
    st.write(f'{len(data["sources"])} 份文件 · {len(points)} 个逻辑点 · {len(rows)} 次采集 · {data["pending"]} 个待审')
    st.dataframe(pd.DataFrame(data["sources"])[["source_file","sha256","document"]])
    if points:
        st.subheader("采集场景")
        st.dataframe(pd.DataFrame(rows),column_order=["SOURCE_FILE","FORM","VISIT","FIELD","UNIT",
            "RESPONSE_TYPE","REVIEW_STATUS","PARSE_CONFIDENCE","SOURCE_XPATH","DP_ID"])
        labels = {row["DP_ID"]:row["SOURCE_FILE"]+" · "+row["FORM"]+" · "+row["FIELD"]+" · "+row["DP_ID"] for row in rows}
        st.subheader("同名候选与人工复核")
        st.json(data["candidates"],expanded=False)
        lookup = {label:k for k,label in labels.items()}
        key = lookup[st.selectbox("选择数据点",list(lookup),key=f"point-{sid}")]
        p = points[key]
        selected = [row for row in rows if row["DP_ID"]==key]
        st.write(f"操作影响该点全部 {len(selected)} 次采集")
        st.json(selected,expanded=False)
        choices = [key]+[k for k in points if k!=key]
        target = lookup[st.selectbox("确认独立时保留当前点，归并时选择目标点",[labels[k] for k in choices],
                              key=f"target-{sid}-{key}")]
        if target!=key:
            st.warning("归并后使用目标点的字段定义，目标点须重新复核。")
            st.json([row for row in rows if row["DP_ID"]==target])
        with st.form(f"decision-{sid}-{key}-{p.REVISION}-{target}-{points[target].REVISION}"):
            actor = st.text_input("审核人")
            reason = st.text_input("依据")
            if st.form_submit_button("确认当前点独立并复核" if target==key else "确认归并"):
                try:
                    decide(db,sid,p,points[target],actor,reason)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        with st.expander("修订字段或解除归并"):
            for alias,root in data["source_ids"].items():
                if root==key and alias!=key:
                    st.write(alias)
                    with st.form(f"undo-{sid}-{alias}"):
                        who = st.text_input("操作人")
                        why = st.text_input("解除原因")
                        if st.form_submit_button("解除归并"):
                            try:
                                from crf.workflow import unlink
                                unlink(db,sid,alias,p,who,why)
                                st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
            with st.form(f"edit-{sid}-{key}-{p.REVISION}"):
                field = st.text_input("字段",p.FIELD)
                unit = st.text_input("单位",p.UNIT)
                kinds = ["UNKNOWN","DATE","TEXT","NUMBER","SINGLE","MULTIPLE"]
                kind = st.selectbox("类型",kinds,index=kinds.index(p.RESPONSE_TYPE))
                options = st.text_area("选项，每行一项","\n".join(p.RESPONSE_OPTIONS))
                who = st.text_input("修订人")
                why = st.text_input("修改原因")
                if st.form_submit_button("保存并重新待审"):
                    try:
                        edit(db,sid,p,who,why,FIELD=field,UNIT=unit,RESPONSE_TYPE=kind,
                             RESPONSE_OPTIONS=options.splitlines(),REVIEW_STATUS="PENDING")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
    st.subheader("QC 与审核历史")
    st.dataframe(pd.DataFrame(data["qc"]))
    st.dataframe(pd.DataFrame(data["history"]))
    for label,obj in (("Registry",data),("QC",data["qc"])):
        st.download_button("下载复核用 "+label,json.dumps(obj,ensure_ascii=False,indent=2).encode(),
                           f'{label}-{data["batch"][:12]}.json',"application/json")


def main():
    st.title("研究级 CRF 数据点注册表")
    study = st.text_input("研究编号").strip()
    files = st.file_uploader("选择同一研究的一份或多份空白 DOCX",type=["docx"],accept_multiple_files=True)
    if not study or not files:
        return
    selection = (study,[f.file_id for f in files])
    with closing(connect(Path(__file__).with_name("study-review.sqlite"))) as db:
        if st.button("导入或打开同一批次"):
            st.session_state.pop("batch",None)
            try:
                st.session_state.batch = selection,intake(db,study,[(f.name,f.getvalue()) for f in files])
            except ValueError as exc:
                st.error(str(exc))
        active = st.session_state.get("batch")
        if active and active[0]==selection:
            review(db,active[1])


if __name__=="__main__":
    main()

