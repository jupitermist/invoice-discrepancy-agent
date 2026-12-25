"""Fill an empty database with the synthetic demo data."""
import sqlite3

from . import data


def seed(conn: sqlite3.Connection) -> None:
    """Insert vendors, purchase orders, deliveries, contracts, invoices and vendor emails."""
    conn.executemany("INSERT INTO vendors VALUES (?, ?)", data.VENDORS)
    conn.executemany("INSERT INTO purchase_orders VALUES (?, ?, ?, ?, ?)", data.PURCHASE_ORDERS)
    conn.executemany(
        "INSERT INTO deliveries (po_number, quantity_received, received_at) VALUES (?, ?, ?)",
        data.DELIVERIES)
    conn.executemany(
        "INSERT INTO contracts (vendor, item, unit_price, effective_date) VALUES (?, ?, ?, ?)",
        data.CONTRACTS)
    conn.executemany("INSERT INTO invoices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", data.INVOICES)
    conn.executemany(
        "INSERT INTO vendor_emails (vendor, received_at, subject, body) VALUES (?, ?, ?, ?)",
        data.VENDOR_EMAILS)
    conn.commit()
