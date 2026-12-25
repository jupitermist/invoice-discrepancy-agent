import inspect
from pathlib import Path

from app.intake import intake
from app.tools import Toolbox

APP_DIR = Path(__file__).parent.parent / "app"


def test_agent_has_no_approve_or_payment_tool():
    tools = {name for name, _ in inspect.getmembers(Toolbox, inspect.isfunction)
             if not name.startswith("_")}
    assert tools == {"find_purchase_order", "get_delivery_record", "get_contract_price",
                     "get_vendor_emails", "get_vendor_record", "find_related_invoices",
                     "submit_proposal"}


def test_application_code_never_touches_the_answer_key():
    for path in APP_DIR.glob("*.*"):
        assert "answer_key" not in path.read_text(encoding="utf-8"), path.name


def test_database_holds_no_expected_answers(conn):
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert not any("answer" in t for t in tables)


def test_answer_key_covers_every_invoice_and_the_code_path(conn, answer_key):
    ids = {r["id"] for r in conn.execute("SELECT id FROM invoices")}
    assert set(answer_key) == ids
    code_path = {i for i, a in answer_key.items() if a["path"] == "code"}
    needs_agent = set(intake(conn))
    assert code_path == ids - needs_agent
