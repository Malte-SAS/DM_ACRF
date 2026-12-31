"""Registry UI for exception-based review."""
from contextlib import closing
from pathlib import Path
import sqlite3
import streamlit as st
from crf import freeze, standards
from crf.auto_review import screen,queue
from crf.storage import connect
from crf.workflow import intake
from crf.review_excel import workbook
from registry_app import process,split_panel,standards_panel,version_panel
from study_review import review
from ui.questions import pending_cards,render_card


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
    if not pending:
        st.success("没有待审数据点。冻结前请查看批次 QC。")
    all_points = st.checkbox("查看全部记录、修订或解除归并",key=f"all-{sid}")
    if all_points:
        st.dataframe(summary,hide_index=True)
        review(db,sid)
    elif pending:
        cards = pending_cards(data,why)
        labels = [card["label"] for card in cards]
        ids = [card["dp_id"] for card in cards]
        active_key = f"active-question-{sid}"
        preferred = st.session_state.get(active_key)
        index = ids.index(preferred) if preferred in ids else 0
        chosen = st.selectbox("待审问题",labels,index=index,key=f"question-{sid}")
        st.session_state[active_key] = ids[labels.index(chosen)]
        show_tech = st.checkbox("显示技术标识（追溯用）",key=f"tech-{sid}")
        render_card(db,sid,cards[labels.index(chosen)],show_tech)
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
