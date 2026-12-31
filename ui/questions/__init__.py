"""中文业务问题审核卡片。

- cards: 纯函数，把待审数据点组织为「同名判断 / 单位缺失 / 选项不明 / 待确认」卡片；
- actions: 卡片动作到现有 Phase 1 工作流（decide / storage.edit）的薄适配层；
- render: Streamlit 渲染，默认隐藏技术标识，仅展示业务语言。
"""
from .cards import build_card, build_side, conflict_reasons, original_text, pending_cards
from .render import render_card

__all__ = ["build_card", "build_side", "conflict_reasons", "original_text",
           "pending_cards", "render_card"]
