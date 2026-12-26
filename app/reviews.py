"""A person's review of a proposal. Each proposal is decided at most once."""
import sqlite3
from datetime import datetime, timezone

from .proposals import latest_proposal


class ReviewError(Exception):
    """The proposal cannot be decided."""


def add_review(conn: sqlite3.Connection, proposal_id: int, outcome: str, reviewer: str) -> dict:
    """Store the outcome of the latest proposal of an invoice."""
    proposal = conn.execute("SELECT invoice_id FROM proposals WHERE id = ?",
                            (proposal_id,)).fetchone()
    if proposal is None:
        raise LookupError(f"unknown proposal {proposal_id}")
    if latest_proposal(conn, proposal["invoice_id"])["id"] != proposal_id:
        raise ReviewError("A newer proposal exists for this invoice.")
    review = {"proposal_id": proposal_id, "outcome": outcome, "reviewer": reviewer,
              "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        with conn:
            conn.execute("INSERT INTO reviews (proposal_id, outcome, reviewer, decided_at)"
                         " VALUES (:proposal_id, :outcome, :reviewer, :decided_at)", review)
    except sqlite3.IntegrityError:
        raise ReviewError("This proposal has already been decided.") from None
    return review
