"""Intake: matched invoices get a system approve proposal; the rest are left for the agent."""
import sqlite3

from .matching import find_mismatches
from .proposals import add_proposal


def intake(conn: sqlite3.Connection) -> list[str]:
    """Create system proposals for matched invoices. Returns the ids that need the agent."""
    needs_agent = []
    for inv in conn.execute("SELECT * FROM invoices ORDER BY id").fetchall():
        mismatches = find_mismatches(conn, inv)
        if mismatches:
            needs_agent.append(inv["id"])
        else:
            add_proposal(conn, inv["id"], "approve",
                         "Invoice matches the PO, delivery and contract; tax and total recomputed.",
                         [f"po:{inv['po_number']}", f"delivery:{inv['po_number']}"], "system")
    return needs_agent
