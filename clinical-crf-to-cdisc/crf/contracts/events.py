"""Trusted freeze-event accessors for Room 03 (R03-02).

A ``frozen_ref`` is only verifiable against append-only ``registry_event`` FREEZE
rows (protected by ``crf/freeze.py`` triggers). This module exposes that event
source to the contract layer without altering any existing public API.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import freeze
from .model import FrozenEvent


def frozen_events_from_db(db: Any, sid: int) -> list[FrozenEvent]:
    """Export FREEZE rows from the append-only ``registry_event`` table."""
    events: list[FrozenEvent] = []
    for row in freeze.events(db, sid):
        if row.get("action") != "FREEZE" or not row.get("sha256"):
            continue
        events.append(FrozenEvent(
            version=int(row["version"]),
            sha256=str(row["sha256"]),
            actor=str(row.get("actor") or ""),
            reason=str(row.get("reason") or ""),
            created=row.get("created"),
        ))
    return events


def events_from_payload(payload: Any) -> list[FrozenEvent]:
    """Normalize a JSON event list, ``{"events": [...]}`` or ``freeze.events`` rows."""
    rows = payload.get("events", []) if isinstance(payload, dict) and "events" in payload else payload
    if not isinstance(rows, list):
        raise ValueError("冻结事件资料必须是 JSON 数组或含 events 数组的对象")
    events: list[FrozenEvent] = []
    for row in rows:
        if not isinstance(row, dict) or row.get("action", "FREEZE") != "FREEZE":
            continue
        if not row.get("sha256"):
            continue
        events.append(FrozenEvent.model_validate(row))
    return events


def load_frozen_events(path: str | Path) -> list[FrozenEvent]:
    """Load trusted FREEZE events from a JSON file for CLI verification."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return events_from_payload(payload)
