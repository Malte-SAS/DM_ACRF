"""卡片动作到现有 Phase 1 工作流的适配层。

不新增数据表、不改变既有状态机与冻结保护：
- 独立确认 / 归并：沿用 ``crf.workflow.decide``（含类型、单位、选项一致性校验与从属链保护）；
- 暂缓：沿用 ``crf.storage.edit``，保持 ``PENDING`` 并写一条审核历史，因此仍计入待审、
  刷新时因 REVISION>1 不会再次自动通过，冻结仍被阻止；
- 修订：沿用 ``crf.storage.edit``，只写入人工填写的值并保持 ``PENDING``。
"""
from __future__ import annotations

from crf.models import Point
from crf.storage import edit, load
from crf.workflow import _decide_in_tx, _validate_distinct, decide, snapshot

DEFER_PREFIX = "暂缓："


def _require(actor, reason):
    actor, reason = (actor or "").strip(), (reason or "").strip()
    if not actor or not reason:
        raise ValueError("请填写审核人和依据，二者均不得为空")
    return actor, reason


def confirm_independent(db, sid, point, actor, reason):
    """确认当前数据点独立并复核（REVIEWED，历史操作人为人工审核人）。"""
    actor, reason = _require(actor, reason)
    current = Point.model_validate(point)
    if current.REVIEW_STATUS != "PENDING":
        raise ValueError("仅待审数据点可以确认独立")
    decide(db, sid, current, current, actor, reason)
    return snapshot(db, sid)


def defer(db, sid, point, actor, reason):
    """暂缓：保持待审（PENDING），不修改定义，仅追加一条历史的暂缓记录。"""
    actor, reason = _require(actor, reason)
    current = Point.model_validate(point)
    if current.REVIEW_STATUS != "PENDING":
        raise ValueError("仅待审数据点可以暂缓")
    edit(db, sid, current, actor, DEFER_PREFIX + reason, REVIEW_STATUS="PENDING")
    return snapshot(db, sid)


def revise_definition(db, sid, point, actor, reason, *, unit=None,
                      response_type=None, response_options=None):
    """人工修订定义并保持待审；只接受明确传入的值，不预填、不推断。

    - ``unit``：修订数值字段单位；
    - ``response_type`` + ``response_options``：同时修订响应类型与选项（每项非空且不重复）。
    """
    actor, reason = _require(actor, reason)
    current = Point.model_validate(point)
    if current.REVIEW_STATUS != "PENDING":
        raise ValueError("仅待审数据点可以修订")
    changes = {}
    if unit is not None:
        unit = (unit or "").strip()
        if not unit:
            raise ValueError("请填写修订后的单位，系统不会代为猜测")
        changes["UNIT"] = unit
    if response_type is not None or response_options is not None:
        if response_type is None or response_options is None:
            raise ValueError("修订选项需同时选择响应类型并填写选项")
        if response_type not in ("SINGLE", "MULTIPLE"):
            raise ValueError("响应类型必须为单选或多选")
        options = [str(o).strip() for o in response_options if str(o).strip()]
        if len(options) < 2:
            raise ValueError("至少填写两个选项，每行一项；系统不会猜测缺失选项")
        if len({o.casefold() for o in options}) != len(options):
            raise ValueError("选项不得重复")
        changes["RESPONSE_TYPE"] = response_type
        changes["RESPONSE_OPTIONS"] = options
    if not changes:
        raise ValueError("没有需要保存的修订内容")
    edit(db, sid, current, actor, reason, REVIEW_STATUS="PENDING", **changes)
    return snapshot(db, sid)


def merge_group(db, sid, retained_id, alias_ids, actor, reason):
    """把若干数据点原子地归并到明确保留项 ``retained_id``。

    修复 R02-01：整组先在同一事务内完成预校验（保留项与全部被归并项均存在、均未归并、
    被归并方无从属来源、类型/选项/单位完全一致），全部通过后才在同一个事务里逐条写入；
    任一条校验失败或写库异常都由事务整体回滚，数据点、版本与审核历史保持调用前状态。
    """
    actor, reason = _require(actor, reason)
    aliases = [a for a in dict.fromkeys(alias_ids) if a != retained_id]
    if not aliases:
        raise ValueError("请至少选择一条要归并的记录")
    with db:
        db.execute("BEGIN IMMEDIATE")
        r = load(db, sid)
        points = r.points
        if retained_id not in points:
            raise ValueError("数据点已变化，请刷新后重试")
        target = points[retained_id]
        # 全组预校验：任一条不满足都先失败，此时尚未写入任何记录
        group = []
        for alias in aliases:
            if alias not in points:
                raise ValueError("数据点已变化，请刷新后重试")
            point = points[alias]
            _validate_distinct(r, point, target)
            group.append(point)
        # 单事务逐条写入；任何异常都会回滚整组，不留下部分归并
        for point in group:
            updated, target = _decide_in_tx(db, sid, r, point, target, actor, reason)
            r.points[point.DP_ID] = updated
            r.points[retained_id] = target
    return snapshot(db, sid)
