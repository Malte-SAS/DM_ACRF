"""Invariant checks for the unified Point / Scene / Source contract."""
from __future__ import annotations

from typing import Any

from .migrate import primary_sources, source_identities
from .model import CONTRACT_VERSION, ContractDocument, FrozenEvent, FrozenRef


class ContractError(ValueError):
    """Raised when a contract document violates a hard invariant."""

    def __init__(self, code: str, details: list[str]):
        self.code = code
        self.details = list(details)
        super().__init__(f"{code}: " + "; ".join(details))


def diff_sources(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare the complete source inventory and the primary acquisition sources."""
    b, a = source_identities(before), source_identities(after)
    pb, pa = primary_sources(before), primary_sources(after)
    return {
        "before_count": len(b),
        "after_count": len(a),
        "added": sorted(a - b),
        "removed": sorted(b - a),
        "equal": b == a,
        "primary_before_count": len(pb),
        "primary_after_count": len(pa),
        "primary_added": sorted(pa - pb),
        "primary_removed": sorted(pb - pa),
        "primary_equal": pb == pa,
    }


def validate(doc: ContractDocument | dict[str, Any],
             expect_sources: set[str] | None = None,
             frozen_events: list[dict[str, Any] | FrozenEvent] | None = None) -> dict[str, Any]:
    """Validate references, source-set equality, link uniqueness and null/submission semantics.

    Frozen-event checks are split into two layers (R03-02):
    * Internal consistency: ``frozen_events[]`` embedded in the document can only
      prove that ``frozen_ref`` agrees with the copy inside the same file; a
      contradiction raises ``FROZEN_EVENT_MISMATCH``.
    * Independent verification: ``VERIFIED`` is granted only when ``frozen_events``
      is supplied separately (from ``crf.contracts.events.frozen_events_from_db``,
      ``--frozen-events`` or an explicit API argument) and its FREEZE row matches
      both ``version`` and ``sha256``. Without independent evidence the report stays
      ``UNVERIFIED`` (``status="UNVERIFIED"``), never ``VERIFIED``/``PASS``.

    Returns a machine-readable verification report; raises ``ContractError`` on any
    dangling reference, source-set loss/fabrication, inferred submission decision,
    duplicate link or frozen-event contradiction/conflict.
    """
    c = ContractDocument.model_validate(doc) if isinstance(doc, dict) else doc
    dangling: list[str] = []
    semantics: list[str] = []
    duplicates: list[str] = []
    frozen_errors: list[str] = []

    points = c.points
    scenes = c.scenes
    sources = c.sources
    source_locations = {atom.location for atom in sources.values()}
    rule_ids = {rule.get("rule_id") for rule in c.rules}
    doc_manifests = {b["location"]: b for b in c.blocks if b.get("type") == "source"}
    block_locations = {b["location"] for b in c.blocks}

    for dp, p in points.items():
        if p.canonical_dp_id not in points:
            dangling.append(f"point.{dp}.canonical_dp_id -> {p.canonical_dp_id}")
        if p.review_status.startswith("LINK:") and p.review_status[5:] not in points:
            dangling.append(f"point.{dp}.review_status -> {p.review_status}")
        for m in p.mappings:
            expected_version = getattr(c.versions, m.STANDARD, None)
            if expected_version != m.VERSION:
                dangling.append(f"point.{dp}.mapping.{m.STANDARD} version {m.VERSION} != {expected_version}")
            if not m.MAPPING_RATIONALE.strip():
                semantics.append(f"point.{dp}.mapping 缺少 MAPPING_RATIONALE")
        if not p.mappings and p.submission_status == "SUBMITTED":
            semantics.append(f"point.{dp}: 空映射不能标记为 SUBMITTED")
        if p.submission_status != "UNASSESSED":
            decision = p.submission_decision
            if not decision or not decision.actor.strip() or not decision.reason.strip():
                semantics.append(
                    f"point.{dp}: 空映射不等于不提交（{p.submission_status} 必须有人工依据 "
                    f"submission_decision.actor / reason）")
            elif decision.status != p.submission_status:
                semantics.append(f"point.{dp}: submission_decision.status 与 SUBMISSION_STATUS 不一致")
            elif decision.rule_ref not in rule_ids:
                dangling.append(f"point.{dp}.submission_decision.rule_ref -> {decision.rule_ref}")

    for provisional, target in c.source_ids.items():
        if target not in points:
            dangling.append(f"source_ids[{provisional}] -> {target}")
    for dp, payload in c.provisional_points.items():
        status = payload.get("REVIEW_STATUS", "")
        if status.startswith("LINK:") and status[5:] not in points:
            dangling.append(f"provisional_points[{dp}].REVIEW_STATUS -> {status}")

    for sid, scene in scenes.items():
        if scene.study != c.study:
            dangling.append(f"scene.{sid}.study -> {scene.study}")

    for src_id, atom in sources.items():
        if atom.location in doc_manifests:
            manifest = doc_manifests[atom.location]
            if atom.sha256 != manifest.get("sha256") or atom.source_file != manifest.get("source_file"):
                dangling.append(f"source.{src_id}: 文档指纹/文件名与来源清单不一致")
        if c.blocks and atom.location not in block_locations:
            dangling.append(f"source.{src_id}.location -> {atom.location} (block 缺失)")
        for linked in atom.linked_locations:
            if c.blocks and linked not in block_locations:
                dangling.append(f"source.{src_id}.linked -> {linked}")

    for b in c.blocks:
        if b.get("location") not in source_locations:
            dangling.append(f"block.{b['location']} 无对应 source")
        for linked in b.get("linked", []):
            if linked not in source_locations:
                dangling.append(f"block.{b['location']}.linked -> {linked}")
        for key, value in b.get("context", {}).items():
            if key.endswith("_LOCATION") and isinstance(value, str) and value and value not in source_locations:
                dangling.append(f"block.{b['location']}.context.{key} -> {value}")

    primary_by_point: dict[str, int] = {}
    seen_link_ids: set[str] = set()
    seen_business_keys: set[tuple[str, str, str, str]] = set()
    for link in c.links:
        # R03-03: link_id 与业务关联组合均唯一；不同 role/source/scene 的合法多对多不受影响。
        business_key = (link.dp_id, link.scene_id, link.source_id, link.role)
        if link.link_id in seen_link_ids:
            duplicates.append(f"link.{link.link_id}: link_id 重复")
        if business_key in seen_business_keys:
            duplicates.append(
                f"link.{link.link_id}: 业务关联 ({link.dp_id}, {link.scene_id}, "
                f"{link.source_id}, {link.role}) 重复")
        seen_link_ids.add(link.link_id)
        seen_business_keys.add(business_key)
        if link.dp_id not in points:
            dangling.append(f"link.{link.link_id}.dp_id -> {link.dp_id}")
        if link.scene_id not in scenes:
            dangling.append(f"link.{link.link_id}.scene_id -> {link.scene_id}")
        if link.source_id not in sources:
            dangling.append(f"link.{link.link_id}.source_id -> {link.source_id}")
        if link.rule_ref not in rule_ids:
            dangling.append(f"link.{link.link_id}.rule_ref -> {link.rule_ref}")
        if link.role == "PRIMARY":
            primary_by_point[link.dp_id] = primary_by_point.get(link.dp_id, 0) + 1
    for dp in points:
        if primary_by_point.get(dp, 0) < 1:
            dangling.append(f"point.{dp} 无 PRIMARY 采集来源")

    def _matches(event: FrozenEvent, ref: FrozenRef) -> bool:
        return (event.action == "FREEZE"
                and (event.study is None or event.study == c.study)
                and event.version == ref.version
                and event.sha256 == ref.sha256)

    internal_events = c.frozen_events
    external_events = ([FrozenEvent.model_validate(e) if isinstance(e, dict) else e
                        for e in frozen_events] if frozen_events is not None else None)
    frozen_verification = "NOT_APPLICABLE"
    frozen_source = "NOT_APPLICABLE"
    internal_consistency = "NOT_APPLICABLE"
    if c.frozen_ref:
        if c.frozen_ref.study != c.study or c.frozen_ref.batch != c.batch:
            dangling.append("frozen_ref 与 study/batch 不一致")
        if len(c.frozen_ref.sha256) != 64:
            dangling.append("frozen_ref.sha256 不是 SHA-256")
        # 1) 内部一致性：内嵌事件只证明同一文件内部是否自洽，不构成独立核验依据。
        if internal_events:
            if any(_matches(e, c.frozen_ref) for e in internal_events):
                internal_consistency = "MATCH"
            else:
                internal_consistency = "MISMATCH"
                known = sorted(e.version for e in internal_events)
                frozen_errors.append(
                    f"frozen_ref.version={c.frozen_ref.version} / sha256={c.frozen_ref.sha256} "
                    f"与内嵌 frozen_events 内部矛盾（内嵌事件版本={known}；"
                    f"同版本摘要={'不匹配' if c.frozen_ref.version in known else '不存在'}）")
        else:
            internal_consistency = "ABSENT"
        # 2) 独立核验：仅外部可信事件源可给出 VERIFIED，缺资料则保留 UNVERIFIED。
        if not external_events:
            frozen_verification = "UNVERIFIED"
            frozen_source = "NONE"
        else:
            frozen_source = "INDEPENDENT"
            if any(_matches(e, c.frozen_ref) for e in external_events):
                frozen_verification = "VERIFIED"
            else:
                known = sorted(e.version for e in external_events
                               if e.study is None or e.study == c.study)
                frozen_errors.append(
                    f"frozen_ref.version={c.frozen_ref.version} / "
                    f"sha256={c.frozen_ref.sha256} 与独立提供的 registry_event FREEZE 行不符"
                    f"（外部事件版本={known}；同版本摘要="
                    f"{'不匹配' if c.frozen_ref.version in known else '不存在'}）")

    if dangling:
        raise ContractError("DANGLING_REFERENCE", sorted(set(dangling)))
    if semantics:
        raise ContractError("EMPTY_MAPPING_NOT_SUBMITTED", sorted(set(semantics)))
    if frozen_errors:
        raise ContractError("FROZEN_EVENT_MISMATCH", sorted(set(frozen_errors)))
    if duplicates:
        raise ContractError("DUPLICATE_LINK", sorted(set(duplicates)))
    if expect_sources is not None:
        found = source_identities(c.model_dump())
        added, removed = sorted(found - expect_sources), sorted(expect_sources - found)
        if added or removed:
            raise ContractError("SOURCE_SET_MISMATCH", [f"新增={added}", f"丢失={removed}"])

    report = {
        "contract_version": CONTRACT_VERSION,
        "study": c.study,
        "batch": c.batch,
        "frozen_version": c.frozen_ref.version if c.frozen_ref else None,
        "frozen_event_verification": frozen_verification,
        "frozen_event_source": frozen_source,
        "frozen_event_internal_consistency": internal_consistency,
        "frozen_event_embedded_count": len(internal_events),
        "frozen_event_external_count": len(external_events or []),
        "counts": {
            "points": len(c.points),
            "provisional_points": len(c.provisional_points),
            "scenes": len(c.scenes),
            "sources": len(c.sources),
            "links": len(c.links),
            "primary_links": sum(x.role == "PRIMARY" for x in c.links),
            "mappings": sum(len(p.mappings) for p in c.points.values()),
        },
        "source_identities": len(source_identities(c.model_dump())),
        "primary_source_identities": len(primary_sources(c.model_dump())),
        "empty_mapping_points": sorted(dp for dp, p in c.points.items() if not p.mappings),
        "submitted_points": sorted(dp for dp, p in c.points.items()
                                   if p.submission_status in ("SUBMITTED", "NOT_SUBMITTED")),
        "rules": sorted(rule_ids),
        "status": "UNVERIFIED" if frozen_verification == "UNVERIFIED" else "PASS",
    }
    return report
