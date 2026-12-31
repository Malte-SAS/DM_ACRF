from contextlib import closing

from crf import contracts
from crf.workflow import snapshot
from test_room02_questions import screened, uat_files, pending_cards, actions


def test_uat_merge_preserves_contract_sources():
    db, sid, before, why, _ = screened("BATCH1", uat_files())
    with closing(db):
        expected = contracts.source_identities(before)
        assert before["pending"] == 2
        retained, alias = pending_cards(before, why)[0]["group"]
        actions.merge_group(db, sid, retained, [alias], "DM", "核对两份体重采集")
        assert snapshot(db, sid)["pending"] == 1
        actions.confirm_independent(db, sid, snapshot(db, sid)["points"][retained], "DM", "确认保留项")
        after = snapshot(db, sid)
        assert after["pending"] == 0
        contract = contracts.from_snapshot(after)
        assert contracts.validate(contract, expect_sources=expected)["status"] == "PASS"

