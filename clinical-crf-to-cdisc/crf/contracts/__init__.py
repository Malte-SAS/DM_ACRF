"""Room 03: unified data-point, acquisition-scene and source contract.

Public contract is defined by ``model.py`` (entities and keys), ``migrate.py``
(lossless v1 <-> v2 conversion) and ``validate.py`` (invariants).
"""
from .migrate import from_snapshot, primary_sources, source_identities, to_snapshot
from .model import (
    CONTRACT_VERSION, NULL_SEMANTICS, RULE_BASIS, RULE_VERSION,
    AcquisitionScene, ContractDocument, FrozenRef, LogicalPoint,
    SourceAtom, SourceLink, SubmissionDecision,
    link_id_for, scene_id_for, source_id_for,
)
from .validate import ContractError, diff_sources, validate

__all__ = [
    "CONTRACT_VERSION", "NULL_SEMANTICS", "RULE_BASIS", "RULE_VERSION",
    "AcquisitionScene", "ContractDocument", "ContractError", "FrozenRef",
    "LogicalPoint", "SourceAtom", "SourceLink", "SubmissionDecision",
    "diff_sources", "from_snapshot", "link_id_for", "primary_sources",
    "scene_id_for", "source_id_for", "source_identities", "to_snapshot", "validate",
]
