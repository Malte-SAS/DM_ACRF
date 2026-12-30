"""Split one source occurrence without changing the read-only DOCX."""
import json
from uuid import uuid4

from .storage import load
from .workflow import _record


def split_occurrence(db, sid, location, point, actor, reason):
    if not actor.strip() or not reason.strip():
        raise ValueError("需填写操作人及拆分依据")
    with db:
        db.execute("BEGIN IMMEDIATE")
        r = load(db, sid)
        key = point.DP_ID
        if r.points.get(key) != point:
            raise ValueError("版本已变化，请刷新")
        occurrences = {o.LOCATION:o for o in r.occurrences}
        if location not in occurrences or occurrences[location].DP_ID != key:
            raise ValueError("采集位置与数据点不匹配")
        if sum(o.DP_ID == key for o in r.occurrences) < 2:
            raise ValueError("仅一次采集，不能拆分")
        children = set()
        new_id = "DP_" + uuid4().hex[:24]
        for block in r.blocks:
            ctx = block.get("context", {})
            if ctx.get("PARENT_LOCATION") == location:
                if ctx.get("PARENT_DP_ID") != key or block["location"] not in occurrences:
                    raise ValueError("父问题链接不一致，需先复核")
                ctx["PARENT_DP_ID"] = new_id
                children.add(occurrences[block["location"]].DP_ID)
            if block["location"] == location:
                block.setdefault("context", {}).setdefault("ORIGINAL_DP_ID", key)
        affected = children | {key}
        for k in affected:
            p = r.points[k]
            if p.mappings or p.SUBMISSION_STATUS != "UNASSESSED":
                raise ValueError("仅允许拆分未映射的采集点")
            if p.REVIEW_STATUS.startswith("LINK:") or any(
                q.REVIEW_STATUS == "LINK:"+k for q in r.points.values()
            ):
                raise ValueError("请先解除相关数据点的归并")
        new = point.model_copy(update=dict(DP_ID=new_id, REVISION=1, REVIEW_STATUS="PENDING"))
        note = f"拆分 {key} → {new_id}，位置 {location}。{reason}"
        db.execute("INSERT INTO data_point VALUES(?,?,?,?)",
                   (sid,new_id,1,new.model_dump_json(exclude={"mappings"})))
        moved = occurrences[location].model_copy(update={"DP_ID":new_id})
        if db.execute("UPDATE data_point_occurrence SET dp=?,payload=? WHERE study=? AND path=? AND dp=?",
                      (new_id,moved.model_dump_json(),sid,location,key)).rowcount != 1:
            raise ValueError("来源记录不一致")
        db.execute("UPDATE study SET blocks=? WHERE id=?", (json.dumps(r.blocks),sid))
        for k in sorted(affected):
            _record(db,sid,r.points[k],"PENDING",actor,note)
        db.execute("INSERT INTO review_history VALUES(?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                   (sid,new_id,1,actor,note,point.model_dump_json(),new.model_dump_json()))
    return new_id
