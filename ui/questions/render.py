"""Streamlit 渲染层：中文业务问题卡片。

界面默认只展示业务语言（文件、访视、原文、疑问、建议、动作）；DP_ID、SOURCE_XPATH
等技术标识默认隐藏，勾选“显示技术标识（追溯用）”后才展开。
"""
from __future__ import annotations

import streamlit as st

from .actions import confirm_independent, defer, merge_group, revise_definition

KIND_TITLES = {
    "same_name": "同名判断", "missing_unit": "单位缺失",
    "missing_options": "选项不明", "other": "待确认",
}
TYPE_CHOICES = {"单选": "SINGLE", "多选": "MULTIPLE"}


def _key(prefix, sid, card):
    cur = card["current"]
    return f"{prefix}-{sid}-{cur['dp_id']}-{cur['revision']}"


def _render_side(side, current=False):
    mark = "　（当前查看）" if current else ""
    st.markdown(f"**{side['file_label']}**{mark}")
    st.write(f"字段：{side['field']}（{side['type_label']}）")
    st.write(f"单位：{side['unit_label']}")
    if side["type"] in ("SINGLE", "MULTIPLE") or side["options"]:
        st.write(f"选项：{side['options_label']}")
    st.write(f"访视：{side['visit_label']}")
    st.write(f"表单：{side['form_label']}")
    st.write(f"状态：{side['status']}｜采集次数：{side['occurrence_count']}")
    st.markdown("原文：")
    for occ in side["occurrences"]:
        extra = []
        if occ["record"]:
            extra.append(f"记录号 {occ['record']}")
        if occ["condition"]:
            extra.append(f"条件：{occ['condition']}")
        extra.append(f"{occ['layout']}，解析可信度{occ['confidence']}")
        st.markdown(f"- {occ['original']}　〔{'；'.join(extra)}〕")


def _render_independent(db, sid, card):
    st.markdown("**逐条确认独立并复核**（仅作用于当前查看的这一条）")
    with st.form(_key("independent", sid, card)):
        actor = st.text_input("独立确认人", key=_key("ind-actor", sid, card))
        reason = st.text_input("独立确认依据", key=_key("ind-reason", sid, card))
        if st.form_submit_button("确认当前点独立并复核"):
            try:
                confirm_independent(db, sid, card["point"], actor, reason)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def _render_merge(db, sid, card):
    cur = card["current"]
    labels = {}
    for index, side in enumerate(card["sides"], 1):
        labels[side["dp_id"]] = (
            f"保留项 {index}｜{side['file_label']} · {side['field']}"
            f"（{side['visit_label']}，{side['occurrence_count']} 次采集）")
    rev = "-".join(f"{s['dp_id'][-6:]}{s['revision']}" for s in card["sides"])
    form_key = f"merge-{sid}-{cur['dp_id']}-{rev}"
    with st.form(form_key):
        st.markdown("**合并为同一概念**：须明确保留哪一条，并填写依据")
        chosen = st.radio("保留哪一条（归并后以保留项为准）", list(labels.values()),
                          index=None, key=f"merge-retain-{form_key}")
        actor = st.text_input("归并审核人", key=f"merge-actor-{form_key}")
        reason = st.text_input("归并依据", key=f"merge-reason-{form_key}")
        if st.form_submit_button("确认归并（保留所选）"):
            if chosen is None:
                st.error("请先明确保留哪一条记录")
            else:
                retained = next(k for k, v in labels.items() if v == chosen)
                aliases = [s["dp_id"] for s in card["sides"] if s["dp_id"] != retained]
                try:
                    merge_group(db, sid, retained, aliases, actor, reason)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _render_revise(db, sid, card):
    kind = card["revise_kind"]
    point = card["point"]
    with st.form(_key("revise", sid, card)):
        if kind == "missing_unit":
            st.markdown("**修订单位**（由人工对照原文填写，系统不猜填）")
            unit = st.text_input("修订后的单位", value="", key=_key("rev-unit", sid, card))
            actor = st.text_input("修订人", key=_key("rev-actor", sid, card))
            reason = st.text_input("修订原因", key=_key("rev-reason", sid, card))
            if st.form_submit_button("保存修订并继续待审"):
                try:
                    revise_definition(db, sid, point, actor, reason, unit=unit)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        elif kind == "missing_options":
            st.markdown("**修订选项**（由人工对照原文填写，系统不猜填）")
            type_label = st.selectbox("响应类型（单选或多选）", list(TYPE_CHOICES),
                                      index=None, placeholder="请选择单选或多选",
                                      key=_key("rev-type", sid, card))
            existing = "\n".join(o.strip() for o in point["RESPONSE_OPTIONS"] if o.strip())
            options_text = st.text_area("修订后的选项（每行一项）", value=existing,
                                        key=_key("rev-options", sid, card))
            actor = st.text_input("修订人", key=_key("rev-actor", sid, card))
            reason = st.text_input("修订原因", key=_key("rev-reason", sid, card))
            if st.form_submit_button("保存修订并继续待审"):
                try:
                    if type_label is None:
                        raise ValueError("请选择响应类型（单选或多选）")
                    revise_definition(db, sid, point, actor, reason,
                                      response_type=TYPE_CHOICES[type_label],
                                      response_options=options_text.splitlines())
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        else:
            st.info("该问题需在“查看全部记录、修订或解除归并”中修订字段定义。")


def _render_defer(db, sid, card):
    with st.form(_key("defer", sid, card)):
        st.markdown("**暂缓**：保持待审，不计入已审；刷新不会新增审核历史")
        actor = st.text_input("暂缓操作人", key=_key("defer-actor", sid, card))
        reason = st.text_input("暂缓原因", key=_key("defer-reason", sid, card))
        if st.form_submit_button("暂缓（保持待审）"):
            try:
                defer(db, sid, card["point"], actor, reason)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def _render_tech(card):
    with st.expander("技术标识（追溯用）"):
        for side in card["sides"]:
            st.write(f"DP_ID：{side['dp_id']}")
            st.write(f"来源数据点：{', '.join(o['source_dp'] for o in side['occurrences']) or '—'}")
            st.write(f"SOURCE_XPATH：{side['xpath'] or '—'}")
            for occ in side["occurrences"]:
                st.code(f"{occ['file']} :: {occ['location']}", language=None)


def render_card(db, sid, card, show_tech=False):
    """渲染一张业务问题卡片。"""
    with st.container(border=True):
        st.markdown(f"### {KIND_TITLES[card['kind']]}：{card['field']}")
        cur = card["current"]
        st.caption(f"当前问题：{cur['file_label']} · {cur['visit_label']} · {cur['status']} · 采集 {cur['occurrence_count']} 次")
        st.markdown(f"**疑问**：{card['question']}")
        st.markdown(f"**建议**：{card['suggestion']}")
        if card["reasons"]:
            st.caption("规则待确认原因：" + card["reasons_label"])
        if card["kind"] == "same_name":
            st.markdown("**原文对照（并排）**")
            columns = st.columns(len(card["sides"]))
            for column, side in zip(columns, card["sides"]):
                with column:
                    _render_side(side, current=(side["dp_id"] == card["dp_id"]))
        else:
            st.markdown("**原文与当前定义**")
            _render_side(cur, current=True)
        st.divider()
        if card["kind"] == "same_name":
            if "merge" in card["actions"]:
                _render_merge(db, sid, card)
            else:
                st.error("不能归并：" + card["merge_block_reason"])
        if "revise" in card["actions"]:
            _render_revise(db, sid, card)
        if "independent" in card["actions"]:
            _render_independent(db, sid, card)
        _render_defer(db, sid, card)
        if show_tech:
            _render_tech(card)
