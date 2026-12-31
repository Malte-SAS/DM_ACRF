import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path

import pytest
from crf import storage, freeze, standards
from crf.workflow import intake
from crf.auto_review import screen, ACTOR

ROOT = Path(__file__).resolve().parents[2]


def inputs():
    return [(name, (ROOT / "UAT-01" / name).read_bytes())
            for name in ("A-Matrix.docx", "B-Visit.docx")]


def hashes():
    return {name: hashlib.sha256(data).hexdigest() for name, data in inputs()}


def worker(folder, study, barrier):
    path = folder / "study.sqlite"
    docs = inputs()
    db = storage.connect(str(path))
    freeze.init(db)
    standards.init(db)
    sid = intake(db, study, docs)
    before, _ = screen(db, sid, docs)
    assert before["pending"] == 2
    assert [h["actor"] for h in before["history"]] == [ACTOR, ACTOR]
    weights = [p for p in storage.load(db, sid).points.values() if p.FIELD == "体重"]
    assert len(weights) == 2
    barrier.wait(45)
    if study == "ROOM01-A":
        storage.edit(db, sid, weights[0], "DM", "模拟修订",
                     FIELD="体重（复核）", REVIEW_STATUS="PENDING")
    db.close()
    barrier.wait(45)
    db = storage.connect(str(path))
    after, _ = screen(db, sid, docs)
    fields = [storage.load(db, sid).points[p.DP_ID].FIELD for p in weights]
    db.close()
    if study == "ROOM01-A":
        assert fields == ["体重（复核）", "体重"]
        assert len(after["history"]) == 3
    else:
        assert after == before
        assert fields == ["体重", "体重"]
    report = dict(study=study, pid=os.getpid(), database=str(path),
                  history=[len(before["history"]), len(after["history"])],
                  weights_before=[p.FIELD for p in weights], weights_after=fields)
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")


def check_paths(a, b):
    if a.resolve() == b.resolve() or (a.exists() and b.exists() and a.samefile(b)):
        raise ValueError("shared database")


def test_shared_rejected(tmp_path):
    with pytest.raises(ValueError, match="shared database"):
        check_paths(tmp_path / "same.sqlite", tmp_path / "same.sqlite")


def test_parallel(tmp_path):
    initial = hashes()
    assert initial == json.loads(Path(__file__).with_name("inputs.json").read_text())
    ctx = mp.get_context("spawn")
    barrier = ctx.Barrier(2)
    folders = [tmp_path / name for name in ("ROOM01-A", "ROOM01-B")]
    paths = [d / "study.sqlite" for d in folders]
    check_paths(*paths)
    jobs = []
    try:
        for folder in folders:
            folder.mkdir()
            job = ctx.Process(target=worker, args=(folder, folder.name, barrier))
            job.start()
            jobs.append(job)
        for job in jobs:
            job.join(110)
            assert job.exitcode == 0
    finally:
        for job in jobs:
            if job.is_alive():
                job.terminate()
                job.join()
    check_paths(*paths)
    reports = [json.loads((d / "report.json").read_text(encoding="utf8")) for d in folders]
    final = hashes()
    assert final == initial
    print(json.dumps(dict(before=initial, after=final, studies=reports), ensure_ascii=False))
