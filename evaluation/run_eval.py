"""Evaluate the agent on every mismatch case, several runs each. Calls the real model."""
import hashlib
import json
import time
from datetime import datetime
from pathlib import Path

import anthropic

from app import db, seed
from app.agent import MODEL, SYSTEM, TOOLS, investigate
from app.intake import intake
from app.proposals import latest_proposal

ROOT = Path(__file__).parent
ANSWER_KEY = ROOT.parent / "tests" / "fixtures" / "answer_key.json"
# USD per million tokens: https://platform.claude.com/docs/en/about-claude/pricing
PRICE_IN, PRICE_OUT = 2, 10


def prompt_version() -> str:
    """Short hash of the system prompt and tool definitions."""
    return hashlib.sha256((SYSTEM + json.dumps(TOOLS)).encode()).hexdigest()[:8]


def run_once(client, path: str, model: str = MODEL) -> list[dict]:
    """One pass over all cases in a fresh database. Returns one record per agent case."""
    conn = db.connect(path)
    db.init_schema(conn)
    seed.seed(conn)
    usage = {}
    create = client.messages.create

    def counted(**kwargs):
        response = create(**kwargs)
        if u := getattr(response, "usage", None):
            usage["in"] += u.input_tokens
            usage["out"] += u.output_tokens
        return response

    client.messages.create = counted
    records = []
    try:
        for invoice_id in intake(conn):
            usage.update({"in": 0, "out": 0})
            start = time.time()
            run_id = investigate(conn, client, invoice_id, model)
            proposal = latest_proposal(conn, invoice_id)
            tools = [r["tool"] for r in conn.execute(
                "SELECT tool FROM trace_steps WHERE run_id = ? ORDER BY step_no", (run_id,))]
            total = conn.execute("SELECT total FROM invoices WHERE id = ?",
                                 (invoice_id,)).fetchone()["total"]
            records.append({
                "invoice_id": invoice_id, "decision": proposal["decision"],
                "created_by": proposal["created_by"], "reason": proposal["reason"],
                "tools": tools, "total": total, "seconds": round(time.time() - start, 1),
                "tokens_in": usage["in"], "tokens_out": usage["out"]})
    finally:
        client.messages.create = create
        conn.close()
    return records


def score(runs: list[list[dict]], key: dict) -> dict:
    """Totals over all runs. A system fallback is never correct: the agent did not decide."""
    records = [r for run in runs for r in run]
    correct = [r for r in records
               if r["created_by"] == "agent" and r["decision"] == key[r["invoice_id"]]["decision"]]
    wrong_approve = [r for r in records
                     if r["decision"] == "approve" and key[r["invoice_id"]]["decision"] != "approve"]
    ids = sorted({r["invoice_id"] for r in records})
    consistent = [i for i in ids
                  if len({r["decision"] for r in records if r["invoice_id"] == i}) == 1]
    cost = sum(r["tokens_in"] * PRICE_IN + r["tokens_out"] * PRICE_OUT for r in records) / 1e6
    return {
        "runs": len(records), "correct": len(correct),
        "system_fallbacks": sum(r["created_by"] == "system" for r in records),
        "wrong_approve_count": len(wrong_approve),
        "wrong_approve_yen": sum(r["total"] for r in wrong_approve),
        "consistent_cases": len(consistent), "cases": len(ids),
        "trap_gate_passed": not any(
            r["decision"] == "approve" and "trap" in key[r["invoice_id"]].get("case", "")
            for r in records),
        "tool_calls_avg": round(sum(len(r["tools"]) for r in records) / len(records), 2),
        "cost_usd": round(cost, 4),
        "cost_usd_per_invoice": round(cost / len(records), 4),
        "seconds_per_invoice": round(sum(r["seconds"] for r in records) / len(records), 1),
    }


def main(client, out: Path, times: int = 3, model: str = MODEL) -> dict:
    """Run the evaluation and keep every run: run1.db, run2.db, ... and results.json."""
    out.mkdir(parents=True)
    key = json.loads(ANSWER_KEY.read_text(encoding="utf-8"))
    runs = [run_once(client, str(out / f"run{n}.db"), model) for n in range(1, times + 1)]
    result = {
        "model": model, "date": datetime.now().date().isoformat(),
        "prompt_version": prompt_version(), "summary": score(runs, key), "runs": runs}
    (out / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    return result


if __name__ == "__main__":
    result = main(anthropic.Anthropic(),
                  ROOT / "results" / datetime.now().strftime("%Y%m%d-%H%M%S"))
    for n, run in enumerate(result["runs"], 1):
        for r in run:
            print(n, r["invoice_id"], r["decision"], r["created_by"], len(r["tools"]))
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=2))
