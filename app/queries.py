"""Read queries behind the API."""
import json
import sqlite3

from .matching import find_mismatches
from .proposals import latest_proposal


def invoices(conn: sqlite3.Connection) -> list[dict]:
    """Every invoice with its latest proposal and that proposal's review."""
    result = []
    for inv in conn.execute("SELECT * FROM invoices ORDER BY id").fetchall():
        proposal = latest_proposal(conn, inv["id"])
        review = proposal and conn.execute("SELECT * FROM reviews WHERE proposal_id = ?",
                                           (proposal["id"],)).fetchone()
        result.append({
            **dict(inv),
            "needs_agent": bool(find_mismatches(conn, inv)),
            "proposal": proposal and {**dict(proposal),
                                      "evidence": json.loads(proposal["evidence"])},
            "review": review and dict(review),
        })
    return result


def trace(conn: sqlite3.Connection, invoice_id: str) -> list[dict]:
    """All recorded tool calls for an invoice, oldest first."""
    rows = conn.execute("SELECT * FROM trace_steps WHERE invoice_id = ? ORDER BY id",
                        (invoice_id,))
    return [{**dict(r), "arguments": json.loads(r["arguments"]),
             "result": json.loads(r["result"])} for r in rows]
