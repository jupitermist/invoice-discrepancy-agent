"""Code-side invoice check: compare an invoice with the PO, delivery and contract records."""
import sqlite3

TAX_PERCENT = 10


def calc_tax(subtotal: int) -> int:
    """Demo tax rule: 10% of the invoice subtotal, fractions of a yen dropped."""
    return subtotal * TAX_PERCENT // 100


def contract_price_at(conn: sqlite3.Connection, vendor: str, item: str, date: str) -> int | None:
    """Contract unit price in force on the given date, or None."""
    row = conn.execute(
        "SELECT unit_price FROM contracts WHERE vendor = ? AND item = ? AND effective_date <= ?"
        " ORDER BY effective_date DESC LIMIT 1", (vendor, item, date)).fetchone()
    return row["unit_price"] if row else None


def earlier_duplicate(conn: sqlite3.Connection, inv: sqlite3.Row) -> sqlite3.Row | None:
    """The first earlier invoice (lower id) with the same vendor, number, date, total and PO."""
    return conn.execute(
        "SELECT * FROM invoices WHERE id < ? AND vendor = ? AND invoice_number = ?"
        " AND invoice_date = ? AND total = ? AND po_number = ? ORDER BY id LIMIT 1",
        (inv["id"], inv["vendor"], inv["invoice_number"], inv["invoice_date"], inv["total"],
         inv["po_number"])).fetchone()


def is_duplicate(conn: sqlite3.Connection, inv: sqlite3.Row) -> bool:
    """True if the invoice repeats an earlier one."""
    return earlier_duplicate(conn, inv) is not None


def delivery_summary(conn: sqlite3.Connection, po_number: str) -> sqlite3.Row:
    """Total quantity received and last delivery date (both NULL if nothing was delivered)."""
    return conn.execute(
        "SELECT SUM(quantity_received) AS qty, MAX(received_at) AS last_date"
        " FROM deliveries WHERE po_number = ?", (po_number,)).fetchone()


def bank_differs(conn: sqlite3.Connection, inv: sqlite3.Row) -> bool:
    """True if the invoice bank account is not the vendor's registered one (or none is registered)."""
    row = conn.execute("SELECT bank_account FROM vendors WHERE vendor = ?",
                       (inv["vendor"],)).fetchone()
    return row is None or row["bank_account"] != inv["bank_account"]


def find_mismatches(conn: sqlite3.Connection, inv: sqlite3.Row) -> list[str]:
    """Reasons the invoice does not match the records. Empty list means matched."""
    po = conn.execute("SELECT * FROM purchase_orders WHERE po_number = ?",
                      (inv["po_number"],)).fetchone()
    if po is None:
        return ["no_po"]
    delivery = delivery_summary(conn, inv["po_number"])
    contract = (contract_price_at(conn, inv["vendor"], inv["item"], delivery["last_date"])
                if delivery["last_date"] else None)
    subtotal = inv["quantity"] * inv["unit_price"]
    checks = {
        "vendor": inv["vendor"] != po["vendor"],
        "item": inv["item"] != po["item"],
        "quantity_vs_po": inv["quantity"] != po["quantity"],
        "quantity_vs_delivery": inv["quantity"] != (delivery["qty"] or 0),
        "price_vs_po": inv["unit_price"] != po["unit_price"],
        "price_vs_contract": inv["unit_price"] != contract,
        "tax": inv["tax"] != calc_tax(subtotal),
        "total": inv["total"] != subtotal + calc_tax(subtotal),
        "bank_account": bank_differs(conn, inv),
        "duplicate": is_duplicate(conn, inv),
    }
    return [name for name, failed in checks.items() if failed]
