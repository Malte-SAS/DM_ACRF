import json
from pathlib import Path
import pandas as pd
import streamlit as st
from crf.parser import parse
from crf.storage import connect, save, load, edit
from crf.qc import report


def show(db,sid):
    r = load(db,sid)
    st.caption(f"{r.study} · {r.filename} · 页码按分页标记估算")
    rows = list(r.rows())
    if rows:
        df = pd.DataFrame(rows)
        st.subheader("表单")
        st.dataframe(df[["FORM_ID","FORM","VISIT"]].drop_duplicates())
        st.subheader(f"{len(r.points)} 个逻辑数据点 · {len(rows)} 次采集")
        st.dataframe(df)
        key = st.selectbox("编辑数据点",list(r.points),format_func=lambda k:r.points[k].FIELD+" "+k)
        p = r.points[key]
        st.warning(f"保存将影响该点全部 {sum(df.DP_ID==key)} 次采集")
        with st.form(f"{sid}-{key}-{p.REVISION}"):
            field = st.text_input("字段",p.FIELD)
            types = ["UNKNOWN","NUMBER","DATE","TEXT","SINGLE","MULTIPLE"]
            kind = st.selectbox("类型",types,index=types.index(p.RESPONSE_TYPE))
            options = st.text_area("选项（每行一项）","\n".join(p.RESPONSE_OPTIONS))
            unit = st.text_input("单位",p.UNIT)
            done = st.checkbox("已复核",p.REVIEW_STATUS=="REVIEWED")
            actor = st.text_input("修改人")
            reason = st.text_input("修改原因")
            if st.form_submit_button("保存修订"):
                try:
                    edit(db,sid,p,actor,reason,FIELD=field,UNIT=unit,RESPONSE_TYPE=kind,
                         RESPONSE_OPTIONS=options.splitlines(),REVIEW_STATUS="REVIEWED" if done else "PENDING")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    qc = report(r)
    st.subheader("解析 QC · DUPLICATE 表示重复采集候选")
    st.dataframe(pd.DataFrame(qc))
    history = pd.read_sql_query("SELECT * FROM review_history WHERE study=?",db,params=(sid,))
    st.dataframe(history)
    for label,obj in [("Registry",r.model_dump() | {"rows":rows,"history":history.to_dict("records")}),("QC",qc)]:
        st.download_button("下载 "+label,json.dumps(obj,ensure_ascii=False,indent=2).encode(),
                           f"{label}-{sid}.json","application/json")


def main():
    st.title("Word CRF 解析与复核")
    study = st.text_input("研究编号").strip()
    file = st.file_uploader("上传 DOCX",type=["docx"])
    if not study or file is None:
        return
    db = connect(Path(__file__).with_name("registry.sqlite"))
    try:
        if st.button("解析或读取已有版本"):
            st.session_state.pop("active",None)
            try:
                sid = save(db,parse(file.getvalue(),file.name,study))
                st.session_state.active = (study,file.file_id,sid)
            except Exception as e:
                st.error(f"解析失败，请保留原文件并人工检查。{e}")
        active = st.session_state.get("active")
        if active and active[:2]==(study,file.file_id):
            show(db,active[2])
    finally:
        db.close()


if __name__=="__main__":
    main()
