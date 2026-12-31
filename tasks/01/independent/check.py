import hashlib
import importlib.metadata as meta
import json
import multiprocessing as mp
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from docx import Document

root = Path.cwd()
sys.path[:0] = [str(root/'clinical-crf-to-cdisc'), str(root/'tests/baseline')]
import test_isolation as suite


def run(folder, barrier):
    suite.ROOT = folder.parent
    suite.worker(folder, folder.name, barrier)


if __name__ == '__main__':
    here = Path(__file__).parent
    ref = root/'tasks/01'
    expected = [s for s in (ref/'nodes.txt').read_text().splitlines() if '::' in s]
    actual = [s.split(' PASSED')[0] for s in (here/'results.txt').read_text().splitlines() if ' PASSED' in s]
    table = [s.split('|')[2] for s in (ref/'regression.md').read_text(encoding='utf8').splitlines() if '|PASS|PASS|' in s]
    assert [s for s in (here/'nodes.txt').read_text(encoding='utf-8-sig').splitlines() if '::' in s] == expected == actual == table and len(set(actual)) == 49
    assert sorted(d.name+'=='+d.version for d in meta.distributions()) == (ref/'requirements.txt').read_text().splitlines()
    print(sys.version, sqlite3.sqlite_version, '49 nodes and dependency versions matched')
    work = Path(tempfile.mkdtemp(prefix='review01-'))
    suite.ROOT = work
    (work/'UAT-01').mkdir()
    for filename, extra in [('A-Matrix.docx','身高：___ cm'), ('B-Visit.docx','出生日期：YYYY-MM-DD')]:
        doc = Document()
        doc.add_paragraph('体重：___ kg')
        doc.paragraphs[0].insert_paragraph_before(extra)
        doc.save(work/'UAT-01'/filename)
    before = suite.hashes()
    ctx = mp.get_context('spawn')
    barrier = ctx.Barrier(2)
    jobs = []
    for study in ('ROOM01-A','ROOM01-B'):
        folder = work/study
        folder.mkdir()
        job = ctx.Process(target=run,args=(folder,barrier))
        job.start()
        jobs.append(job)
    for job in jobs:
        job.join(100)
        assert job.exitcode == 0
    assert before == suite.hashes()
    print('unchanged',before)
    for study, count in [('ROOM01-A',3),('ROOM01-B',2)]:
        folder = work/study
        print((folder/'report.json').read_text(encoding='utf8'))
        with sqlite3.connect((folder/'study.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            names = db.execute('select name from study').fetchall()
            history = db.execute('select count(*) from review_history').fetchone()[0]
            assert names == [(study,)] and history == count
            print('SQL', names, history)
    print('PASS')

