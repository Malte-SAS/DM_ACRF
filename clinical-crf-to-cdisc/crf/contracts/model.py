"""Unified logical-point / acquisition-scene / source contract for Room 03.

The contract is a JSON-level normalization of the existing Phase 1 snapshot.
It does not alter ``crf/schema.sql`` or any existing public function signature.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from ..models import Mapping, Versions

CONTRACT_VERSION = "registry-contract/2.0"
RULE_VERSION = "SYSTEM:CRF_RULES_V1"
DEFAULT_SCOPE = "PHASE1_REVIEW_ONLY"

SUBMISSION_UNASSESSED = "UNASSESSED"
SUBMISSION_SUBMITTED = "SUBMITTED"
SUBMISSION_NOT_SUBMITTED = "NOT_SUBMITTED"
SubmissionStatus = Literal["UNASSESSED", "SUBMITTED", "NOT_SUBMITTED"]

LinkRole = Literal[
    "PRIMARY", "LABEL", "HEADER", "OPTION", "INSTRUCTION",
    "PARENT", "LINKED", "CONTEXT", "DOCUMENT",
]

CONTEXT_KEYS = (
    "LABEL_LOCATION", "HEADER_LOCATION", "PARENT_LOCATION",
    "INSTRUCTION_LOCATION",
)
CELL_RE = re.compile(r"/w:tr(?:\[(\d+)\])?/w:tc(?:\[(\d+)\])?")
SUBMISSION_RULE = "RULE:SUBMISSION_DECISION_V1"

NULL_SEMANTICS: dict[str, str] = {
    "mappings": "[] 表示尚未建立映射，SUBMISSION_STATUS 必须为 UNASSESSED（待人工判定）；"
                "绝不能仅凭空映射、相似度或缺省值推断 NOT SUBMITTED。",
    "SUBMISSION_STATUS": "UNASSESSED=未判定；SUBMITTED/NOT_SUBMITTED 仅允许在人工依据"
                         "（submission_decision.actor 与 reason 非空）下赋值。",
    "REVIEW_STATUS": "PENDING=待审；REVIEWED=已复核；LINK:<dp_id>=归并至规范数据点。"
                     "自动通过由历史 actor=SYSTEM:CRF_RULES_V1 区分，不改变枚举。",
    "UNIT": "'' 表示单位未明确（UNIT_UNSPECIFIED），数值点须人工确认，非“无单位”。",
    "RESPONSE_OPTIONS": "[] 表示选项未明确（OPTIONS_UNSPECIFIED），单选/多选点须人工确认。",
    "SOURCE_PAGE": "null 表示页码估计不可用（PAGE_ESTIMATE_UNAVAILABLE），不能以 0 代替；"
                   "主键为 (SOURCE_DOCUMENT, SOURCE_XPATH) / LOCATION，页码仅作定位参考。",
    "frozen_ref": "null 表示活动工作快照；非 null 指向经 sha256 校验的冻结版本。",
    "frozen_events": "内嵌 FREEZE 事件快照，仅用于内部一致性检查；不能作为独立核验依据。"
                     "只有可信登记库或单独提供的外部事件确认 version+sha256 后才标记 VERIFIED，"
                     "缺少独立依据时保持 UNVERIFIED。",
    "source_ids": "provisional_dp_id -> canonical_dp_id 的归并映射，不删除任何来源。",
}

RULE_BASIS: list[dict[str, Any]] = [
    {
        "rule_id": RULE_VERSION,
        "version": "1",
        "module": "crf/auto_review.py, crf/triage.py",
        "basis": ["STUDY_WORKFLOW.md", "UAT-01/AUTO_REVIEW.md"],
        "scope": "仅在初次、无冲突、来源可追溯且独立覆盖核查通过时自动通过采集复核",
        "evidence": "review_history.actor 与 review_history.reason",
    },
    {
        "rule_id": "RULE:SOURCE_IDENTITY_V1",
        "version": "1",
        "module": "crf/contracts/migrate.py",
        "basis": ["STUDY_WORKFLOW.md §操作 2", "crf/workflow.py:intake/snapshot"],
        "scope": "以 LOCATION=<doc_id>#<xpath> 作为来源唯一键，跨访视/跨文档均保留独立来源",
        "evidence": "sources[].location 与 links[].source_id",
    },
    {
        "rule_id": "RULE:SCENE_CONTEXT_V1",
        "version": "1",
        "module": "crf/contracts/migrate.py",
        "basis": ["crf/layout.py:register", "PHASE1_REGISTRY.md §从导入到冻结 2"],
        "scope": "LABEL/HEADER/INSTRUCTION/PARENT 块归入同一采集场景，形成一场景多来源",
        "evidence": "links[].role 与 blocks[].context",
    },
    {
        "rule_id": "RULE:BLOCK_LINK_V1",
        "version": "1",
        "module": "crf/contracts/migrate.py",
        "basis": ["crf/layout.py:interpret", "STUDY_WORKFLOW.md §操作 2"],
        "scope": "问题段与紧随其后的选项段通过 blocks[].linked 并入同一场景来源",
        "evidence": "links[].role=LINKED 与 blocks[].linked",
    },
    {
        "rule_id": SUBMISSION_RULE,
        "version": "1",
        "module": "crf/contracts/validate.py",
        "basis": ["STUDY_WORKFLOW.md §后续阶段约束", "tasks/03/README.md"],
        "scope": "空映射不等于不提交；域选择、非标准、NOT SUBMITTED 与衍生须留人工依据",
        "evidence": "points[].submission_decision 与 review_history",
    },
    {
        "rule_id": "RULE:FROZEN_EVENT_V1",
        "version": "1",
        "module": "crf/freeze.py, crf/contracts/events.py, crf/contracts/validate.py",
        "basis": ["crf/freeze.py:read/events", "tasks/03/REVIEW.md:R03-02"],
        "scope": "内嵌 frozen_events 仅检内部一致性；只有可信登记库或单独提供的外部 FREEZE 行"
                 "确认 version+sha256 后才标 VERIFIED，否则 UNVERIFIED；矛盾与冲突拒绝并定位",
        "evidence": "frozen_events[] 与 frozen_ref",
    },
]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


def key(prefix: str, parts: list[Any]) -> str:
    """Stable, deterministic identifier derived from canonical JSON."""
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return prefix + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def source_id_for(study: str, location: str) -> str:
    return key("SRC_", [CONTRACT_VERSION, study, location])


def scene_id_for(study: str, visit: str, form_id: str, section_id: str,
                 repeat_group_id: str = "", record_index: str = "") -> str:
    return key("SC_", [CONTRACT_VERSION, study, visit, form_id, section_id,
                       repeat_group_id, record_index])


def link_id_for(dp_id: str, scene_id: str, source_id: str, role: str) -> str:
    return key("LK_", [dp_id, scene_id, source_id, role])


class SubmissionDecision(Record):
    status: Literal["SUBMITTED", "NOT_SUBMITTED"]
    actor: str
    reason: str
    basis: list[str] = Field(default_factory=list)
    rule_ref: str = SUBMISSION_RULE


class SourceAtom(Record):
    """One immutable, addressable acquisition source (block or document manifest)."""
    source_id: str
    location: str
    document: str = ""
    source_file: str = ""
    sha256: str = ""
    xpath: str = ""
    page: int | None = None
    page_estimated: bool = True
    table: str = ""
    row: int | None = None
    column: int | None = None
    block_type: str = ""
    text: str = ""
    linked_locations: list[str] = Field(default_factory=list)


class AcquisitionScene(Record):
    """One acquisition context (visit / form / section / repeat record)."""
    scene_id: str
    study: str
    visit: str
    form_id: str
    section_id: str
    form: str
    section: str
    repeat_group_id: str = ""
    record_index: str = ""
    scene_key: str = ""


class LogicalPoint(Record):
    """Canonical data point identity after human merge decisions."""
    dp_id: str
    canonical_dp_id: str
    field: str
    response_type: str
    response_options: list[str] = Field(default_factory=list)
    unit: str = ""
    submission_status: SubmissionStatus = "UNASSESSED"
    review_status: str = "PENDING"
    revision: PositiveInt = 1
    rule_version: str = RULE_VERSION
    mappings: list[Mapping] = Field(default_factory=list)
    source_dp_ids: list[str] = Field(default_factory=list)
    submission_decision: SubmissionDecision | None = None


class SourceLink(Record):
    """Ternary many-to-many association: point <-> scene <-> source."""
    link_id: str
    dp_id: str
    scene_id: str
    source_id: str
    source_dp_id: str
    role: LinkRole
    rule_ref: str


class FrozenRef(Record):
    """Pointer to an append-only frozen snapshot in ``registry_event``."""
    study: str
    batch: str
    version: PositiveInt
    sha256: str
    action: Literal["FREEZE"] = "FREEZE"
    actor: str = ""
    reason: str = ""
    created: str | None = None


class FrozenEvent(Record):
    """FREEZE row exported from append-only ``crf.freeze.events``."""
    version: PositiveInt
    sha256: str
    action: Literal["FREEZE"] = "FREEZE"
    study: str | None = None
    actor: str = ""
    reason: str = ""
    created: str | None = None


class ContractDocument(Record):
    contract_version: Literal["registry-contract/2.0"] = CONTRACT_VERSION
    study: str
    batch: str
    frozen_ref: FrozenRef | None = None
    frozen_events: list[FrozenEvent] = Field(default_factory=list)
    versions: Versions = Field(default_factory=Versions)
    scope: str = DEFAULT_SCOPE
    null_semantics: dict[str, str] = Field(default_factory=lambda: dict(NULL_SEMANTICS))
    rules: list[dict[str, Any]] = Field(default_factory=lambda: [dict(r) for r in RULE_BASIS])
    points: dict[str, LogicalPoint] = Field(default_factory=dict)
    provisional_points: dict[str, dict[str, Any]] = Field(default_factory=dict)
    scenes: dict[str, AcquisitionScene] = Field(default_factory=dict)
    sources: dict[str, SourceAtom] = Field(default_factory=dict)
    links: list[SourceLink] = Field(default_factory=list)
    source_ids: dict[str, str] = Field(default_factory=dict)
    blocks: list[dict[str, Any]] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)
    qc: list[dict[str, Any]] = Field(default_factory=list)
    candidates: dict[str, list[str]] = Field(default_factory=dict)
    pending: int = 0
    standards: dict[str, Any] | None = None
    coverage: list[dict[str, Any]] | None = None

    def model_dump_json(self, **kwargs: Any) -> str:
        kwargs.setdefault("ensure_ascii", False)
        kwargs.setdefault("indent", 2)
        return super().model_dump_json(**kwargs)
