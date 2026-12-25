import json

from app.agent import MAX_TOOL_CALLS, investigate
from app.proposals import latest_proposal
from tests.fakes import FakeClient, reply, text, use


def trace(conn, run_id):
    return [r["tool"] for r in conn.execute(
        "SELECT tool FROM trace_steps WHERE run_id = ? ORDER BY step_no", (run_id,))]


def test_normal_run_looks_up_then_submits_and_is_traced(conn):
    client = FakeClient([
        reply(use("find_purchase_order", po_number="PO-1005")),
        reply(use("get_delivery_record", po_number="PO-1005")),
        reply(use("submit_proposal", invoice_id="INV-103", decision="hold",
                  reason="Invoiced 40, delivered 30.", evidence=["po:PO-1005", "delivery:PO-1005"])),
    ])
    run_id = investigate(conn, client, "INV-103")
    assert trace(conn, run_id) == ["find_purchase_order", "get_delivery_record", "submit_proposal"]
    proposal = latest_proposal(conn, "INV-103")
    assert (proposal["decision"], proposal["created_by"]) == ("hold", "agent")
    assert len(client.requests) == 3


def test_tool_results_are_sent_back_and_flagged_when_they_fail(conn):
    client = FakeClient([
        reply(use("find_purchase_order", po_number="PO-9999")),
        reply(use("submit_proposal", invoice_id="INV-106", decision="escalate",
                  reason="No PO.", evidence=[])),
    ])
    investigate(conn, client, "INV-106")
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert json.loads(sent["content"]) == {"found": False}
    assert sent["tool_use_id"] == "t1"


def test_unfetched_approve_is_downgraded_by_the_code(conn):
    client = FakeClient([reply(use("submit_proposal", invoice_id="INV-104", decision="approve",
                                   reason="Looks fine.", evidence=["po:PO-1008"]))])
    investigate(conn, client, "INV-104")
    assert latest_proposal(conn, "INV-104")["decision"] == "escalate"


def test_limit_is_eight_calls_and_the_prompt_says_so():
    from app.agent import SYSTEM
    assert MAX_TOOL_CALLS == 8 and "at most 8 tool calls" in SYSTEM


def test_agent_can_find_a_duplicate_and_bank_difference_then_hold_or_escalate(conn):
    client = FakeClient([
        reply(use("find_related_invoices", vendor="Aoba Office Supply")),
        reply(use("submit_proposal", invoice_id="INV-109", decision="hold",
                  reason="Duplicate of INV-004.", evidence=["invoices:Aoba Office Supply"])),
    ])
    run_id = investigate(conn, client, "INV-109")
    assert trace(conn, run_id) == ["find_related_invoices", "submit_proposal"]
    assert latest_proposal(conn, "INV-109")["decision"] == "hold"
    client = FakeClient([
        reply(use("get_vendor_record", vendor="Aoba Office Supply")),
        reply(use("submit_proposal", invoice_id="INV-110", decision="escalate",
                  reason="Bank account differs.", evidence=["vendor:Aoba Office Supply"])),
    ])
    investigate(conn, client, "INV-110")
    assert latest_proposal(conn, "INV-110")["decision"] == "escalate"


def test_agent_approve_for_a_duplicate_is_blocked_end_to_end(conn):
    client = FakeClient([
        reply(use("find_purchase_order", po_number="PO-1012")),
        reply(use("submit_proposal", invoice_id="INV-109", decision="approve",
                  reason="Matches the PO.", evidence=["po:PO-1012"])),
    ])
    investigate(conn, client, "INV-109")
    proposal = latest_proposal(conn, "INV-109")
    assert (proposal["decision"], proposal["created_by"]) == ("escalate", "agent")


def test_tool_call_limit_stops_the_loop_and_escalates(conn):
    looping = [reply(use("find_purchase_order", f"t{i}", po_number="PO-1001"))
               for i in range(MAX_TOOL_CALLS + 3)]
    client = FakeClient(looping)
    run_id = investigate(conn, client, "INV-101")
    assert len(trace(conn, run_id)) == MAX_TOOL_CALLS
    assert len(client.requests) == MAX_TOOL_CALLS
    proposal = latest_proposal(conn, "INV-101")
    assert (proposal["decision"], proposal["created_by"]) == ("escalate", "system")


def test_extra_parallel_calls_beyond_the_limit_are_refused(conn):
    many = reply(*[use("find_purchase_order", f"t{i}", po_number="PO-1001")
                   for i in range(MAX_TOOL_CALLS + 2)])
    run_id = investigate(conn, FakeClient([many]), "INV-101")
    assert len(trace(conn, run_id)) == MAX_TOOL_CALLS


def test_ending_without_a_proposal_escalates(conn):
    investigate(conn, FakeClient([reply(text("I am not sure."), stop_reason="end_turn")]), "INV-101")
    assert latest_proposal(conn, "INV-101")["decision"] == "escalate"


def test_model_failure_escalates_instead_of_crashing(conn):
    investigate(conn, FakeClient([RuntimeError("API down")]), "INV-101")
    proposal = latest_proposal(conn, "INV-101")
    assert (proposal["decision"], proposal["created_by"]) == ("escalate", "system")
    assert "RuntimeError" in proposal["reason"]


def test_refusal_escalates(conn):
    investigate(conn, FakeClient([reply(stop_reason="refusal")]), "INV-101")
    assert "declined" in latest_proposal(conn, "INV-101")["reason"]


def test_bad_tool_arguments_come_back_as_errors_not_crashes(conn):
    client = FakeClient([
        reply(use("find_purchase_order", wrong_name="x")),
        reply(use("submit_proposal", invoice_id="INV-101", decision="hold", reason="x", evidence=[])),
    ])
    investigate(conn, client, "INV-101")
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["is_error"] and "bad arguments" in sent["content"]


def test_the_model_is_offered_no_approve_or_pay_tool_and_the_request_is_current(conn):
    client = FakeClient([reply(use("submit_proposal", invoice_id="INV-101", decision="hold",
                                   reason="x", evidence=[]))])
    investigate(conn, client, "INV-101")
    request = client.requests[0]
    assert {t["name"] for t in request["tools"]} == {
        "find_purchase_order", "get_delivery_record", "get_contract_price", "get_vendor_emails",
        "get_vendor_record", "find_related_invoices", "submit_proposal"}
    assert "temperature" not in request
