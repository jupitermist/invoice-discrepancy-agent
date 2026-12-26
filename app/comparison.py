"""The comparison table: record values side by side, built by code, never by the model."""
import sqlite3

from .matching import (bank_differs, calc_tax, contract_price_at, delivery_summary,
                       earlier_duplicate, find_mismatches)

COLUMNS = {"invoice": "Invoice", "po": "Purchase order", "delivery": "Delivery record",
           "contract": "Contract", "vendor": "Vendor record",
           "recalculated": "Recalculated from invoice"}


def compare(conn: sqlite3.Connection, inv: sqlite3.Row) -> dict:
    """Rows of values per source, with the sources that differ from the invoice."""
    po = conn.execute("SELECT * FROM purchase_orders WHERE po_number = ?",
                      (inv["po_number"],)).fetchone()
    delivery = delivery_summary(conn, inv["po_number"])
    contract = contract_price_at(conn, inv["vendor"], inv["item"],
                                 delivery["last_date"] or inv["invoice_date"])
    vendor = conn.execute("SELECT bank_account FROM vendors WHERE vendor = ?",
                          (inv["vendor"],)).fetchone()
    subtotal = inv["quantity"] * inv["unit_price"]
    tax = calc_tax(subtotal)
    original = earlier_duplicate(conn, inv)
    mismatches = find_mismatches(conn, inv)
    if po is None:  # matching stops at "no PO"; the checks that need no PO still apply
        mismatches += [name for name, failed in (
            ("price_vs_contract", contract is not None and inv["unit_price"] != contract),
            ("tax", inv["tax"] != tax),
            ("total", inv["total"] != subtotal + tax),
            ("bank_account", bank_differs(conn, inv)),
            ("duplicate", original is not None)) if failed]

    def row(field, label, others, checks):
        return {"field": field, "label": label, "values": {"invoice": inv[field], **others},
                "differs": [source for source, name in checks.items() if name in mismatches]}

    return {
        "columns": COLUMNS,
        "rows": [
            row("quantity", "Quantity",
                {"po": po and po["quantity"], "delivery": delivery["qty"]},
                {"po": "quantity_vs_po", "delivery": "quantity_vs_delivery"}),
            row("unit_price", "Unit price (JPY)",
                {"po": po and po["unit_price"], "contract": contract},
                {"po": "price_vs_po", "contract": "price_vs_contract"}),
            row("tax", "Tax (JPY)", {"recalculated": tax}, {"recalculated": "tax"}),
            row("total", "Total (JPY)", {"recalculated": subtotal + tax},
                {"recalculated": "total"}),
            row("bank_account", "Bank account",
                {"vendor": vendor and vendor["bank_account"]}, {"vendor": "bank_account"}),
        ],
        "mismatches": mismatches,
        "duplicate_of": original and dict(original),
    }
