"""Lossless migration between Phase 1 snapshot JSON and the unified contract."""
from __future__ import annotations

import copy
from typing import Any

from ..models import Mapping, Versions
from .model import (
    CONTEXT_KEYS, CONTRACT_VERSION, DEFAULT_SCOPE, RULE_VERSION,
    AcquisitionScene, ContractDocument, FrozenEvent, FrozenRef, LinkRole, LogicalPoint,
    RULE_BASIS, SourceAtom, SourceLink, link_id_for, scene_id_for, source_id_for,
)

CONTEXT_ROLES: dict[str, LinkRole] = {
    "LABEL_LOCATION": "LABEL",
    "HEADER_LOCATION": "HEADER",
    "INSTRUCTION_LOCATION": "INSTRUCTION",
    "PARENT_LOCATION": "PARENT",
}


def _coords(location: str, context: dict[str, Any]) -> tuple[str, int | None, int | None]:
    row = context.get("SOURCE_ROW")
    col = context.get("SOURCE_COLUMN")
    if row is None or col is None:
        import re
        match = re.search(r"/w:tr(?:\[(\d+)\])?/w:tc(?:\[(\d+)\])?/?(?:w:p(?:\[\d+\]))?$", location)
        if match:
            row = row if row is not None else int(match.group(1) or 1)
            col = col if col is not None else int(match.group(2) or 1)
    return "", row, col


def source_identities(data: dict[str, Any]) -> set[str]:
    """Full set of source location identities referenced by a v1 or v2 document."""
    if data.get("contract_version") == CONTRACT_VERSION:
        return {atom["location"] for atom in data.get("sources", {}).values()}
    found: set[str] = set()
    for row in data.get("rows", []):
        found.add(row["LOCATION"])
        for key in CONTEXT_KEYS:
            if row.get(key):
                found.add(row[key])
    for block in data.get("blocks", []):
        found.add(block["location"])
        found.update(block.get("linked", []))
        for key, value in block.get("context", {}).items():
            if key.endswith("_LOCATION") and isinstance(value, str) and value:
                found.add(value)
    for doc in data.get("sources", []):
        found.add(doc["location"])
    return found


def primary_sources(data: dict[str, Any]) -> set[str]:
    """Set of primary acquisition source locations (v1 rows / v2 PRIMARY links)."""
    if data.get("contract_version") == CONTRACT_VERSION:
        atoms = data.get("sources", {})
        return {atoms[link["source_id"]]["location"] for link in data.get("links", [])
                if link["role"] == "PRIMARY"}
    return {row["LOCATION"] for row in data.get("rows", [])}


def from_snapshot(data: dict[str, Any], frozen_ref: dict[str, Any] | None = None,
                  frozen_events: list[dict[str, Any] | FrozenEvent] | None = None) -> ContractDocument:
    """Normalize a Phase 1 ``workflow.snapshot`` / ``freeze.read`` payload into v2."""
    events = [FrozenEvent.model_validate(e) if isinstance(e, dict) else e
              for e in (frozen_events or [])]
    if data.get("contract_version") == CONTRACT_VERSION:
        doc = ContractDocument.model_validate(data)
        if frozen_events is not None:
            doc.frozen_events = events
        return doc
    study = data["study"]
    batch = data["batch"]
    docs = {b["location"]: b for b in data.get("sources", []) if b.get("type") == "source"}
    blocks = data.get("blocks", [])
    blocks_by_location = {b["location"]: b for b in blocks}

    # 1. Source inventory: every block, linked block, context location and document manifest.
    needed = source_identities(data)
    atoms: dict[str, SourceAtom] = {}
    for location in sorted(needed):
        block = blocks_by_location.get(location, {})
        document = location.split("#", 1)[0]
        xpath = location.split("#", 1)[1] if "#" in location else ""
        doc = docs.get(document, {})
        context = block.get("context", {})
        _, row_no, col_no = _coords(xpath, context)
        atoms[source_id_for(study, location)] = SourceAtom(
            source_id=source_id_for(study, location),
            location=location,
            document=document,
            source_file=str(block.get("source_file") or doc.get("source_file") or ""),
            sha256=str(block.get("sha256") or doc.get("sha256") or ""),
            xpath=xpath,
            page=block.get("page"),
            page_estimated=True,
            table=str(block.get("table") or ""),
            row=row_no,
            column=col_no,
            block_type=str(block.get("type") or ("source" if location in docs else "")),
            text=str(block.get("text") or ""),
            linked_locations=[str(x) for x in block.get("linked", [])],
        )

    # 2. Acquisition scenes and ternary links, preserving row order.
    scenes: dict[str, AcquisitionScene] = {}
    links: list[SourceLink] = []
    seen_links: set[str] = set()
    for row in data.get("rows", []):
        repeat_group = str(row.get("REPEAT_GROUP_ID") or "")
        record_index = "" if row.get("RECORD_INDEX") is None else str(row.get("RECORD_INDEX"))
        key = (str(row.get("VISIT") or ""), str(row.get("FORM_ID") or ""),
               str(row.get("SECTION_ID") or ""), repeat_group, record_index)
        sid = scene_id_for(study, *key)
        scenes.setdefault(sid, AcquisitionScene(
            scene_id=sid,
            study=study,
            visit=key[0],
            form_id=key[1],
            section_id=key[2],
            form=str(row.get("FORM") or ""),
            section=str(row.get("SECTION") or ""),
            repeat_group_id=repeat_group,
            record_index=record_index,
            scene_key="|".join(key),
        ))

        dp_id = row["DP_ID"]
        original_dp = str(row.get("SOURCE_DP_ID") or dp_id)
        associations: list[tuple[str, LinkRole, str]] = [(row["LOCATION"], "PRIMARY", "RULE:SOURCE_IDENTITY_V1")]
        ctx = row.get("context", {})
        if not ctx:
            ctx = blocks_by_location.get(row["LOCATION"], {}).get("context", {})
        for ctx_key, role in CONTEXT_ROLES.items():
            if ctx.get(ctx_key):
                associations.append((ctx[ctx_key], role, "RULE:SCENE_CONTEXT_V1"))
        for linked_location in blocks_by_location.get(row["LOCATION"], {}).get("linked", []):
            associations.append((linked_location, "LINKED", "RULE:BLOCK_LINK_V1"))
        for location, role, rule_ref in associations:
            src_id = source_id_for(study, location)
            lid = link_id_for(dp_id, sid, src_id, role)
            if lid in seen_links:
                continue
            seen_links.add(lid)
            links.append(SourceLink(
                link_id=lid, dp_id=dp_id, scene_id=sid, source_id=src_id,
                source_dp_id=original_dp, role=role, rule_ref=rule_ref,
            ))

    # 3. Canonical logical points, preserving provisional lineage and mapping rationale.
    canonical = set(data.get("points", {}))
    source_ids = {str(k): str(v) for k, v in data.get("source_ids", {}).items()}
    lineage: dict[str, set[str]] = {dp: {dp} for dp in canonical}
    for provisional, target in source_ids.items():
        lineage.setdefault(target, set()).add(provisional)
    for link in links:
        lineage.setdefault(link.dp_id, set()).add(link.source_dp_id)

    points: dict[str, LogicalPoint] = {}
    for dp_id, payload in data.get("points", {}).items():
        points[dp_id] = LogicalPoint(
            dp_id=dp_id,
            canonical_dp_id=dp_id,
            field=payload.get("FIELD", ""),
            response_type=payload.get("RESPONSE_TYPE", "UNKNOWN"),
            response_options=list(payload.get("RESPONSE_OPTIONS") or []),
            unit=payload.get("UNIT", ""),
            submission_status=payload.get("SUBMISSION_STATUS", "UNASSESSED"),
            review_status=payload.get("REVIEW_STATUS", "PENDING"),
            revision=payload.get("REVISION", 1),
            rule_version=payload.get("rule_version", RULE_VERSION),
            mappings=[Mapping.model_validate(m) for m in payload.get("mappings", [])],
            source_dp_ids=sorted(lineage.get(dp_id, {dp_id})),
            submission_decision=(payload.get("submission_decision") if isinstance(
                payload.get("submission_decision"), dict) else None),
        )

    ref = FrozenRef.model_validate(frozen_ref) if frozen_ref else None
    return ContractDocument(
        study=study,
        batch=batch,
        frozen_ref=ref,
        frozen_events=events,
        versions=Versions.model_validate(data.get("versions", {})),
        scope=data.get("scope", DEFAULT_SCOPE),
        points=points,
        provisional_points=copy.deepcopy(data.get("provisional", {})),
        scenes=scenes,
        sources=atoms,
        links=links,
        source_ids=source_ids,
        blocks=copy.deepcopy(blocks),
        history=copy.deepcopy(data.get("history", [])),
        qc=copy.deepcopy(data.get("qc", [])),
        candidates=copy.deepcopy(data.get("candidates", {})),
        pending=data.get("pending", sum(p.review_status != "REVIEWED" for p in points.values())),
        standards=copy.deepcopy(data.get("standards")),
        coverage=copy.deepcopy(data.get("coverage")),
    )


def to_snapshot(contract: ContractDocument | dict[str, Any]) -> dict[str, Any]:
    """Export the contract back into the Phase 1 snapshot shape."""
    doc = ContractDocument.model_validate(contract) if isinstance(contract, dict) else contract
    blocks_by_location = {b["location"]: b for b in doc.blocks}
    rows: list[dict[str, Any]] = []
    for link in doc.links:
        if link.role != "PRIMARY":
            continue
        atom = doc.sources[link.source_id]
        scene = doc.scenes[link.scene_id]
        point = doc.points[link.dp_id]
        row: dict[str, Any] = {
            "DP_ID": point.dp_id,
            "FORM_ID": scene.form_id,
            "SECTION_ID": scene.section_id,
            "FORM": scene.form,
            "SECTION": scene.section,
            "VISIT": scene.visit,
            "SOURCE_FILE": atom.source_file,
            "SOURCE_PAGE": atom.page,
            "SOURCE_TABLE": atom.table,
            "SOURCE_FIELD": point.field,
            "SOURCE_PROMPT": atom.text,
            "LOCATION": atom.location,
        }
        row.update(blocks_by_location.get(atom.location, {}).get("context", {}))
        row["SOURCE_DP_ID"] = link.source_dp_id
        rows.append(row)

    points: dict[str, dict[str, Any]] = {}
    for dp, p in doc.points.items():
        payload: dict[str, Any] = {
            "DP_ID": p.dp_id,
            "FIELD": p.field,
            "RESPONSE_TYPE": p.response_type,
            "RESPONSE_OPTIONS": list(p.response_options),
            "UNIT": p.unit,
            "SUBMISSION_STATUS": p.submission_status,
            "REVIEW_STATUS": p.review_status,
            "REVISION": p.revision,
            "mappings": [m.model_dump() for m in p.mappings],
        }
        # R03-01: 人工决策依据必须随快照往返，否则重新读入会因缺依据被拒。
        # 旧快照无该字段时保持原样，from_snapshot 以 None 兼容。
        if p.submission_decision is not None:
            payload["submission_decision"] = p.submission_decision.model_dump()
        points[dp] = payload
    provisional = copy.deepcopy(doc.provisional_points) if doc.provisional_points else copy.deepcopy(points)
    result: dict[str, Any] = {
        "provisional": provisional,
        "batch": doc.batch,
        "study": doc.study,
        "versions": doc.versions.model_dump(),
        "sources": [b for b in doc.blocks if b.get("type") == "source"],
        "points": points,
        "rows": rows,
        "blocks": copy.deepcopy(doc.blocks),
        "source_ids": dict(doc.source_ids),
        "history": copy.deepcopy(doc.history),
        "qc": copy.deepcopy(doc.qc),
        "candidates": copy.deepcopy(doc.candidates),
        "pending": doc.pending,
        "scope": doc.scope,
    }
    if doc.standards is not None:
        result["standards"] = copy.deepcopy(doc.standards)
    if doc.coverage is not None:
        result["coverage"] = copy.deepcopy(doc.coverage)
    return result
