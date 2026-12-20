import json
from pathlib import Path

import pytest

from app import db, seed

ANSWER_KEY = Path(__file__).parent / "fixtures" / "answer_key.json"


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    db.init_schema(connection)
    seed.seed(connection)
    yield connection
    connection.close()


@pytest.fixture
def answer_key() -> dict:
    return json.loads(ANSWER_KEY.read_text(encoding="utf-8"))
