"""Run from the workspace root with Streamlit."""
import json
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
for folder in (ROOT/".deps", ROOT/"clinical-crf-to-cdisc"):
    if str(folder) not in sys.path:
        sys.path.insert(0,str(folder))

import pandas as pd
import streamlit as st
from crf.layout import interpret, audit, detail
from crf.storage import connect, save, load, edit


def review(db,sid):
    r = load(db,sid)
    rows = detail(r)
    issues = audit(r)
    st.caption(f"{r.filename} · {len(r.points)} 个逻辑点 · {len(rows)} 次采集 · 页码为估算值")
    if rows:
        df = pd.DataFrame(rows)
        st.subheader("表单与访视")
        st.dataframe(df[["FORM_ID","FORM","VISIT"]].drop_duplicates())
        st.subheader("采集明细")
        st.dataframe(df, column_order=["FIELD","VISIT","LAYOUT_TYPE","RESPONSE_TYPE","UNIT",
            "RECORD_INDEX","CONDITION","PARSE_CONFIDENCE","SOURCE_TABLE","LOCATION","DP_ID"])
        k = st.selectbox("复核逻辑点",list(r.points),format_func=lambda x:r.points[x].FIELD+" · "+x)
        p = r.points[k]
        selected = [row for row in rows if row["DP_ID"]==k]
        st.warning(f"修改影响全部 {len(selected)} 次关联采集。误合并请保留待审。")
        with st.expander("核对原文、行列与父问题"):
            st.json(selected)
        with st.form(f"{sid}-{k}-{p.REVISION}"):
            field = st.text_input("字段",p.FIELD)
            types = ["UNKNOWN","NUMBER","DATE","TEXT","SINGLE","MULTIPLE"]
            kind = st.selectbox("类型",types,index=types.index(p.RESPONSE_TYPE))
            unit = st.text_input("单位",p.UNIT)
            options = st.text_area("选项（每行一项）","\n".join(p.RESPONSE_OPTIONS))
            done = st.checkbox("已复核",p.REVIEW_STATUS=="REVIEWED")
            actor = st.text_input("修改人")
            reason = st.text_input("原因")
            if st.form_submit_button("保存修订"):
                try:
                    edit(db,sid,p,actor,reason,FIELD=field,UNIT=unit,RESPONSE_TYPE=kind,
                         RESPONSE_OPTIONS=options.splitlines(),REVIEW_STATUS="REVIEWED" if done else "PENDING")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    st.subheader("QC · DUPLICATE 包含计划内的重复采集")
    st.dataframe(pd.DataFrame(issues))
    history = pd.read_sql_query("SELECT * FROM review_history WHERE study=?",db,params=(sid,))
    with st.expander("修订历史"):
        st.dataframe(history)
    for name,data in [("Registry",r.model_dump() | {"rows":rows,"history":history.to_dict("records")}),("QC",issues)]:
        st.download_button("下载 "+name,json.dumps(data,ensure_ascii=False,indent=2).encode(),
                           f"{name}-layout-{sid}.json","application/json")


def main():
    st.title("通用 CRF · 布局与采集场景复核")
    study = st.text_input("研究编号").strip()
    upload = st.file_uploader("空白 Word CRF",type=["docx"])
    if not study or upload is None:
        return
    with closing(connect(ROOT/"layout-v1.sqlite")) as db:
        if st.button("解析或读取已保存的复核"):
            st.session_state.pop("layout_active",None)
            try:
                sid = save(db,interpret(upload.getvalue(),upload.name,study))
                st.session_state.layout_active = study,upload.file_id,sid
            except Exception as exc:
                st.error(f"解析失败，原件未修改。{exc}")
        active = st.session_state.get("layout_active")
        if active and active[:2]==(study,upload.file_id):
            review(db,active[2])


if __name__=="__main__":
    main()
