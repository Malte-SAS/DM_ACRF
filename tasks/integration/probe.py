import subprocess as sp
from contextlib import closing
from test_room02_questions import screened, uat_files, pending_cards, actions
from crf import contracts, freeze, standards
from crf.workflow import snapshot
from crf.coverage import check_coverage

def git(*args):
    return sp.check_output(["git", *args], encoding="utf8").strip()

assert git("rev-parse","HEAD") == "dc1a001a4da439fb318a36cc54b4d934ee82d665"
expected = {}
for rev in ("7b60e10","bc7c071","c5bc7c5","ff91226"):
    git("merge-base","--is-ancestor",rev,"HEAD")
    print(git("rev-parse",rev))
    changed = git("diff","--name-only","7b60e10",rev).splitlines()
    for row in git("ls-tree","-r",rev).splitlines():
        meta,path=row.split("\t",1)
        if rev=="7b60e10" or (path!="README.md" and path in changed):
            expected[path]=meta
actual = {row.split("\t",1)[1]:row.split("\t",1)[0] for row in git("ls-tree","-r","HEAD").splitlines()}
delta=sorted(p for p in actual.keys() | expected.keys() if actual.get(p)!=expected.get(p))
print("delta",delta)
assert delta==["clinical-crf-to-cdisc/tests/test_batch1.py","pytest.ini","tasks/integration/HANDOFF.md","tasks/integration/results.txt"]
for order in (1,-1):
    files=uat_files()
    db,sid,data,why,_=screened("audit",files)
    with closing(db):
        keep,alias=pending_cards(data,why)[0]["group"][::order]
        actions.merge_group(db,sid,keep,[alias],"DM","归并")
        mid=snapshot(db,sid)
        assert mid["pending"]==1
        actions.confirm_independent(db,sid,mid["points"][keep],"DM","确认")
        state=snapshot(db,sid)
        state["coverage"]=check_coverage(state,files)
        state["standards"]=standards.profile(db,sid)
        v=freeze.freeze(db,sid,state,"DM","冻结")
        saved=freeze.read(db,sid,v)
        obj=contracts.from_snapshot(saved)
        restored=contracts.to_snapshot(obj)
        assert restored["pending"]==0
        assert alias not in restored["points"]
        assert restored["source_ids"]==state["source_ids"]
        assert restored["source_ids"][alias]==keep
        assert {r["SOURCE_DP_ID"] for r in restored["rows"] if r["DP_ID"]==keep}=={keep,alias}
        assert restored["points"][keep]["REVIEW_STATUS"]=="REVIEWED"
        assert restored["history"]==state["history"]
        assert contracts.diff_sources(saved,restored)["equal"]
        assert contracts.source_identities(data)==contracts.source_identities(restored)
        print("PASS",order,"version",v,"history",len(state["history"]),"sources",len(contracts.source_identities(data)))

