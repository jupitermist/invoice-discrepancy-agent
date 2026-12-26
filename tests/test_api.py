import hashlib

import pytest
from fastapi.testclient import TestClient

from app.api import PAGE, RECORDED_DIR, create_app
from tests.fakes import FakeClient, reply, use

NAME = {"reviewer": "Tester"}


def hold(invoice_id):
    return reply(use("submit_proposal", invoice_id=invoice_id, decision="hold",
                     reason="x", evidence=[]))


@pytest.fixture
def recorded():
    return TestClient(create_app("recorded"))


@pytest.fixture
def live(tmp_path):
    fake = FakeClient([hold("INV-101"), hold("INV-101")])
    return TestClient(create_app("live", live_db=tmp_path / "live.db", client=fake))


def test_recorded_mode_is_the_default_and_shows_the_saved_run(monkeypatch):
    monkeypatch.delenv("MODE", raising=False)
    client = TestClient(create_app())
    assert client.get("/api/mode").json() == {
        "mode": "recorded", "model": "claude-sonnet-5-6", "date": "2026-12-26",
        "prompt_version": "4b84386b"}
    assert client.get("/api/health").json() == {"status": "ok"}
    assert len(client.get("/api/invoices").json()) == 15
    assert len(client.get("/api/proposals?status=pending").json()) == 15
    assert client.get("/api/invoices/INV-101/trace").json()[0]["tool"] == "find_purchase_order"
    assert client.get("/api/invoices/INV-101/comparison").status_code == 200
    assert client.get("/api/invoices/INV-999/trace").status_code == 404
    assert client.get("/").headers["content-type"].startswith("text/html")


def test_recorded_mode_never_writes_to_the_server_database(recorded):
    database = RECORDED_DIR / "run1.db"
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    for path in ("/api/proposals/6/approve", "/api/proposals/6/reject",
                 "/api/invoices/INV-101/investigate"):
        assert recorded.post(path, json=NAME).status_code == 403
    for invoice in recorded.get("/api/invoices").json():
        recorded.get(f"/api/invoices/{invoice['id']}/trace")
        recorded.get(f"/api/invoices/{invoice['id']}/comparison")
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before


def test_a_proposal_cannot_be_decided_twice(live):
    proposal_id = live.get("/api/proposals?status=pending").json()[0]["id"]
    assert live.post(f"/api/proposals/{proposal_id}/approve", json=NAME).status_code == 200
    for action in ("approve", "reject"):
        assert live.post(f"/api/proposals/{proposal_id}/{action}", json=NAME).status_code == 409
    review = live.get("/api/invoices").json()[0]["review"]
    assert (review["outcome"], review["reviewer"]) == ("approved", "Tester")
    assert len(live.get("/api/proposals?status=pending").json()) == 4


def test_live_investigation_and_a_superseded_proposal(live):
    def current():
        return next(i for i in live.get("/api/invoices").json() if i["id"] == "INV-101")

    assert current()["proposal"] is None
    assert live.post("/api/invoices/INV-101/investigate").status_code == 200
    old = current()["proposal"]["id"]
    assert live.post("/api/invoices/INV-101/investigate").status_code == 200
    assert live.post(f"/api/proposals/{old}/approve", json=NAME).status_code == 409
    assert live.post("/api/invoices/INV-001/investigate").status_code == 409


def test_review_input_is_checked(live):
    assert live.post("/api/proposals/1/approve", json={"reviewer": "  "}).status_code == 422
    assert live.post("/api/proposals/999/approve", json=NAME).status_code == 404


def test_live_mode_needs_a_key(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        create_app("live", live_db=tmp_path / "live.db")


def test_the_page_never_parses_record_text_as_html():
    page = PAGE.read_text(encoding="utf-8")
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert sink not in page
