import pytest

from app.intake import intake
from app.matching import calc_tax, find_mismatches
from app.proposals import latest_proposal


def invoice(conn, invoice_id):
    return conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()


def test_tax_drops_fractions_of_a_yen():
    assert calc_tax(199) == 19
    assert calc_tax(40000) == 4000


@pytest.mark.parametrize("invoice_id, expected", [
    ("INV-001", []),
    ("INV-002", []),
    ("INV-003", []),
    ("INV-101", ["price_vs_po", "price_vs_contract"]),
    ("INV-102", ["price_vs_po"]),
    ("INV-103", ["quantity_vs_delivery"]),
    ("INV-104", ["quantity_vs_po"]),
    ("INV-105", ["tax", "total"]),
    ("INV-106", ["no_po"]),
    ("INV-107", ["price_vs_po", "price_vs_contract"]),
    ("INV-108", ["quantity_vs_delivery"]),
    ("INV-004", []),
    ("INV-005", []),
    ("INV-109", ["duplicate"]),
    ("INV-110", ["bank_account"]),
])
def test_mismatch_reasons(conn, invoice_id, expected):
    assert find_mismatches(conn, invoice(conn, invoice_id)) == expected


def test_wrong_tax_alone_is_caught(conn):
    conn.execute("UPDATE invoices SET tax = 3999 WHERE id = 'INV-001'")
    assert find_mismatches(conn, invoice(conn, "INV-001")) == ["tax"]


def test_wrong_total_alone_is_caught(conn):
    conn.execute("UPDATE invoices SET total = 44100 WHERE id = 'INV-001'")
    assert find_mismatches(conn, invoice(conn, "INV-001")) == ["total"]


def test_same_amount_with_a_different_number_is_not_a_duplicate(conn):
    assert find_mismatches(conn, invoice(conn, "INV-005")) == []


def test_unregistered_vendor_counts_as_a_bank_account_difference(conn):
    conn.execute("DELETE FROM vendors WHERE vendor = 'Kita Stationery'")
    assert find_mismatches(conn, invoice(conn, "INV-003")) == ["bank_account"]


def test_intake_approves_matched_by_system_and_leaves_the_rest(conn):
    needs_agent = intake(conn)
    assert needs_agent == [f"INV-1{n:02d}" for n in range(1, 11)]
    for invoice_id in ("INV-001", "INV-002", "INV-003", "INV-004", "INV-005"):
        proposal = latest_proposal(conn, invoice_id)
        assert (proposal["decision"], proposal["created_by"]) == ("approve", "system")
    assert latest_proposal(conn, "INV-101") is None
