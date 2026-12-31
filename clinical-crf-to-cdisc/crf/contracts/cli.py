"""Reproducible CLI for migrating and validating Room 03 contract JSON."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .events import load_frozen_events
from .migrate import from_snapshot, source_identities, to_snapshot
from .validate import ContractError, diff_sources, validate


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="cmd", required=True)

    p_migrate = sub.add_parser("migrate", help="v1 快照 JSON -> 统一契约 JSON")
    p_migrate.add_argument("source", type=Path)
    p_migrate.add_argument("target", type=Path)
    p_migrate.add_argument("--frozen-event", type=Path, default=None,
                           help="registry_event 行 JSON，用于写入 frozen_ref")
    p_migrate.add_argument("--frozen-events", type=Path, default=None,
                           help="可信 registry_event FREEZE 行 JSON（数组或 {events:[...]}），用于版本与摘要核验")

    p_export = sub.add_parser("export", help="统一契约 JSON -> v1 快照 JSON")
    p_export.add_argument("source", type=Path)
    p_export.add_argument("target", type=Path)

    p_validate = sub.add_parser("validate", help="校验契约或 v1 快照")
    p_validate.add_argument("source", type=Path)
    p_validate.add_argument("--frozen-events", type=Path, default=None,
                            help="单独提供的可信 registry_event FREEZE 行 JSON（独立核验依据；"
                                 "契约内嵌 frozen_events 仅作内部一致性检查）")
    p_validate.add_argument("--require-verified", action="store_true",
                            help="要求冻结版本已由外部事件核验，否则 UNVERIFIED 时返回非 0")

    p_diff = sub.add_parser("diff", help="比较两份 JSON 的来源集合")
    p_diff.add_argument("before", type=Path)
    p_diff.add_argument("after", type=Path)

    args = cli.parse_args(argv)
    try:
        if args.cmd == "migrate":
            before = _read(args.source)
            ref = _read(args.frozen_event) if args.frozen_event else None
            events = load_frozen_events(args.frozen_events) if args.frozen_events else None
            contract = from_snapshot(before, frozen_ref=ref, frozen_events=events)
            report = validate(contract, expect_sources=source_identities(before),
                              frozen_events=events)
            diff = diff_sources(before, contract.model_dump())
            if not diff["equal"] or not diff["primary_equal"]:
                raise ContractError("SOURCE_SET_MISMATCH", [json.dumps(diff, ensure_ascii=False)])
            _write(args.target, contract.model_dump())
            print(json.dumps({"report": report, "diff": diff}, ensure_ascii=False, indent=2))
        elif args.cmd == "export":
            contract = _read(args.source)
            snapshot = to_snapshot(contract)
            diff = diff_sources(contract, snapshot)
            if not diff["equal"] or not diff["primary_equal"]:
                raise ContractError("SOURCE_SET_MISMATCH", [json.dumps(diff, ensure_ascii=False)])
            _write(args.target, snapshot)
            print(json.dumps({"diff": diff}, ensure_ascii=False, indent=2))
        elif args.cmd == "validate":
            data = _read(args.source)
            events = load_frozen_events(args.frozen_events) if args.frozen_events else None
            report = validate(data, frozen_events=events)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            if args.require_verified and report["status"] == "UNVERIFIED":
                print("UNVERIFIED: 缺少独立可信冻结事件，未核验版本与摘要", file=sys.stderr)
                return 1
        elif args.cmd == "diff":
            print(json.dumps(diff_sources(_read(args.before), _read(args.after)),
                             ensure_ascii=False, indent=2))
    except ContractError as exc:
        print(f"{exc.code}: " + "; ".join(exc.details), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
