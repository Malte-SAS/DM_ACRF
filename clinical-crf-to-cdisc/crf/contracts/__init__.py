"""Room 03: unified data-point, acquisition-scene and source contract.

Public contract is defined by ``model.py`` (entities and keys), ``migrate.py``
(lossless v1 <-> v2 conversion) and ``validate.py`` (invariants).
"""
from .events import events_from_payload, frozen_events_from_db, load_frozen_events
from .migrate import from_snapshot, primary_sources, source_identities, to_snapshot
from .model import (
    CONTRACT_VERSION, NULL_SEMANTICS, RULE_BASIS, RULE_VERSION,
    AcquisitionScene, ContractDocument, FrozenEvent, FrozenRef, LogicalPoint,
    SourceAtom, SourceLink, SubmissionDecision,
    link_id_for, scene_id_for, source_id_for,
)
from .validate import ContractError, diff_sources, validate

__all__ = [
    "CONTRACT_VERSION", "NULL_SEMANTICS", "RULE_BASIS", "RULE_VERSION",
    "AcquisitionScene", "ContractDocument", "ContractError", "FrozenEvent",
    "FrozenRef", "LogicalPoint", "SourceAtom", "SourceLink", "SubmissionDecision",
    "diff_sources", "events_from_payload", "from_snapshot", "frozen_events_from_db",
    "link_id_for", "load_frozen_events", "primary_sources",
    "scene_id_for", "source_id_for", "source_identities", "to_snapshot", "validate",
]
