"""Proposals are append-only: a new proposal never overwrites an earlier one."""
import json
import sqlite3
from datetime import datetime, timezone

DECISIONS = ("approve", "hold", "escalate")


def add_proposal(conn: sqlite3.Connection, invoice_id: str, decision: str, reason: str,
                 evidence: list[str], created_by: str) -> int:
    """Store a proposal and return its id."""
    cur = conn.execute(
        "INSERT INTO proposals (invoice_id, decision, reason, evidence, created_by, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (invoice_id, decision, reason, json.dumps(evidence), created_by,
         datetime.now(timezone.utc).isoformat(timespec="seconds")))
    conn.commit()
    return cur.lastrowid


def latest_proposal(conn: sqlite3.Connection, invoice_id: str) -> sqlite3.Row | None:
    """The newest proposal for an invoice, the one shown for review."""
    return conn.execute("SELECT * FROM proposals WHERE invoice_id = ? ORDER BY id DESC LIMIT 1",
                        (invoice_id,)).fetchone()
