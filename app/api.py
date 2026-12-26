"""The web API and review screen. Recorded mode reads a saved run; live mode runs the agent."""
import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Annotated, Literal

import anthropic
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints

from . import db, queries, seed
from .agent import MODEL, investigate
from .comparison import compare
from .intake import intake
from .matching import find_mismatches
from .reviews import ReviewError, add_review

ROOT = Path(__file__).parent.parent
RECORDED_DIR = ROOT / "evaluation" / "results" / "20261226-055526"
LIVE_DB = ROOT / "live.db"
PAGE = Path(__file__).parent / "static" / "index.html"


class Review(BaseModel):
    reviewer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                               max_length=100)]


def _open(path: Path, read_only: bool) -> sqlite3.Connection:
    """One connection per request; FastAPI may hand it between worker threads."""
    target = f"{path.resolve().as_uri()}?mode=ro" if read_only else path
    conn = sqlite3.connect(target, uri=read_only, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _prepare_live(path: Path) -> None:
    """Create and fill the live database on first start."""
    conn = db.connect(str(path))
    db.init_schema(conn)
    if not conn.execute("SELECT 1 FROM invoices").fetchone():
        seed.seed(conn)
        intake(conn)
    conn.close()


def create_app(mode: str | None = None, recorded_dir: Path = RECORDED_DIR,
               live_db: Path = LIVE_DB, client=None) -> FastAPI:
    """Build the app. The mode comes from MODE unless given."""
    mode = mode or os.environ.get("MODE") or "recorded"
    if mode == "recorded":
        path = recorded_dir / "run1.db"
        saved = json.loads((recorded_dir / "results.json").read_text(encoding="utf-8"))
        info = {"mode": mode, **{k: saved[k] for k in ("model", "date", "prompt_version")}}
    elif mode == "live":
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise RuntimeError("Live mode needs ANTHROPIC_API_KEY.")
            client = anthropic.Anthropic()
        path, info = live_db, {"mode": mode, "model": MODEL}
        _prepare_live(path)
    else:
        raise RuntimeError(f"MODE must be recorded or live, not {mode!r}.")

    app = FastAPI(title="Invoice Discrepancy Agent")
    investigating = threading.Lock()

    def connection():
        conn = _open(path, read_only=mode == "recorded")
        try:
            yield conn
        finally:
            conn.close()

    Conn = Annotated[sqlite3.Connection, Depends(connection)]

    def live_only():
        if mode != "live":
            raise HTTPException(403, "Not available in recorded mode.")

    def find_invoice(conn: Conn, invoice_id: str) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Unknown invoice.")
        return row

    Invoice = Annotated[sqlite3.Row, Depends(find_invoice)]

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(PAGE)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/mode")
    def get_mode():
        return info

    @app.get("/api/invoices")
    def list_invoices(conn: Conn):
        return queries.invoices(conn)

    @app.get("/api/invoices/{invoice_id}/trace")
    def get_trace(conn: Conn, inv: Invoice):
        return queries.trace(conn, inv["id"])

    @app.get("/api/invoices/{invoice_id}/comparison")
    def get_comparison(conn: Conn, inv: Invoice):
        return compare(conn, inv)

    @app.post("/api/invoices/{invoice_id}/investigate", dependencies=[Depends(live_only)])
    def run_agent(conn: Conn, inv: Invoice):
        if not find_mismatches(conn, inv):
            raise HTTPException(409, "This invoice matches the records; the agent is not needed.")
        if not investigating.acquire(blocking=False):
            raise HTTPException(409, "An investigation is already running.")
        try:
            return {"run_id": investigate(conn, client, inv["id"])}
        finally:
            investigating.release()

    @app.get("/api/proposals")
    def list_proposals(conn: Conn, status: Literal["pending"] | None = None):
        return [{**i["proposal"], "review": i["review"]} for i in queries.invoices(conn)
                if i["proposal"] and not (status and i["review"])]

    def decide(conn, proposal_id: int, outcome: str, body: Review) -> dict:
        try:
            return add_review(conn, proposal_id, outcome, body.reviewer)
        except LookupError:
            raise HTTPException(404, "Unknown proposal.") from None
        except ReviewError as e:
            raise HTTPException(409, str(e)) from None

    @app.post("/api/proposals/{proposal_id}/approve", dependencies=[Depends(live_only)])
    def approve(conn: Conn, proposal_id: int, body: Review):
        return decide(conn, proposal_id, "approved", body)

    @app.post("/api/proposals/{proposal_id}/reject", dependencies=[Depends(live_only)])
    def reject(conn: Conn, proposal_id: int, body: Review):
        return decide(conn, proposal_id, "rejected", body)

    return app
