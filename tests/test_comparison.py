import pytest

from app.comparison import compare


def flagged(conn, invoice_id):
    inv = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    result = compare(conn, inv)
    return {r["field"]: r["differs"] for r in result["rows"] if r["differs"]}, result


@pytest.mark.parametrize("invoice_id, expected", [
    ("INV-001", {}),
    ("INV-101", {"unit_price": ["po", "contract"]}),
    ("INV-102", {"unit_price": ["po"]}),
    ("INV-103", {"quantity": ["delivery"]}),
    ("INV-104", {"quantity": ["po"]}),
    ("INV-105", {"tax": ["recalculated"], "total": ["recalculated"]}),
    ("INV-110", {"bank_account": ["vendor"]}),
])
def test_the_right_values_are_flagged(conn, invoice_id, expected):
    assert flagged(conn, invoice_id)[0] == expected


def test_no_po_still_checks_what_it_can(conn):
    conn.execute("UPDATE invoices SET tax = 1, bank_account = 'x' WHERE id = 'INV-106'")
    differs, result = flagged(conn, "INV-106")
    assert set(differs) == {"tax", "bank_account"}
    assert result["mismatches"] == ["no_po", "tax", "bank_account"]
    assert result["rows"][0]["values"]["po"] is None


def test_a_duplicate_names_the_invoice_it_repeats(conn):
    assert flagged(conn, "INV-109")[1]["duplicate_of"]["id"] == "INV-004"
    assert flagged(conn, "INV-004")[1]["duplicate_of"] is None
