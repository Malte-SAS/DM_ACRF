"""Create an independent first-pass review package from a read-only DOCX."""
import argparse
import json
from contextlib import closing
from pathlib import Path

from .parser import parse
from .qc import report
from .storage import connect, load, save


def snapshot(source: Path, study: str, destination: Path):
    if source.suffix.lower() != ".docx" or not study.strip():
        raise ValueError("需要 DOCX 文件和研究编号")
    registry = parse(source.read_bytes(), source.name, study.strip())
    destination.mkdir(parents=True, exist_ok=False)
    with closing(connect(destination / "registry.sqlite")) as db:
        persisted = load(db, save(db, registry))
    outputs = {
        "Registry.json": persisted.model_dump() | {"rows": list(persisted.rows()), "history": []},
        "QC.json": report(persisted),
    }
    for name, payload in outputs.items():
        with (destination / name).open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
    return persisted


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("study")
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    result = snapshot(args.source, args.study, args.destination)
    print(result.sha256, len(result.points), len(result.occurrences))
