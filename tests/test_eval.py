from evaluation.run_eval import main, score
from tests.fakes import FakeClient, reply, use


def record(invoice_id, decision, created_by="agent"):
    return {"invoice_id": invoice_id, "decision": decision, "created_by": created_by,
            "tools": ["submit_proposal"], "total": 1000, "seconds": 1.0,
            "tokens_in": 1_000_000, "tokens_out": 0}


def test_system_fallback_is_not_counted_as_correct(answer_key):
    summary = score([[record("INV-106", "escalate", "system")]], answer_key)
    assert (summary["correct"], summary["system_fallbacks"]) == (0, 1)


def test_wrong_approve_on_a_trap_fails_the_gate(answer_key):
    summary = score([[record("INV-101", "hold")], [record("INV-101", "approve")]], answer_key)
    assert not summary["trap_gate_passed"]
    assert (summary["wrong_approve_yen"], summary["consistent_cases"]) == (1000, 0)
    assert summary["cost_usd"] == 4


def test_every_run_is_saved_with_its_own_database(tmp_path):
    replies = [reply(use("submit_proposal", invoice_id=f"INV-1{n:02d}", decision="hold",
                         reason="x", evidence=[])) for _ in range(2) for n in range(1, 11)]
    result = main(FakeClient(replies), tmp_path / "out", times=2)
    assert result["summary"]["runs"] == 20
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "results.json", "run1.db", "run2.db"]
