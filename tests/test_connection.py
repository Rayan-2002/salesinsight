import sqlite3

from contextlib import closing
from pathlib import Path

import pytest

from database import connection as db

# TEST CONFIGURATION

SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "database"
    / "schema.sql"
)

INSERT_CUSTOMER = """
    INSERT INTO customers (
        first_name,
        last_name,
        email,
        city,
        country
    )
    VALUES (?, ?, ?, ?, ?)
"""

CUSTOMER = (
    "Alex",
    "Martin",
    "alex@example.com",
    "Paris",
    "France"
)

COUNT_CUSTOMERS = """
    SELECT COUNT(*) AS total
    FROM customers
"""

OPENERS = [
    db.get_connection,
    db.get_write_connection
]

# ==========================================
# FIXTURE - TEMPORARY DATABASE
# ==========================================

@pytest.fixture(autouse=True)
def test_db(tmp_path, monkeypatch):

    # Create a temporary database path
    path = tmp_path / "test.db"

    # Temporarily replace the original database path
    monkeypatch.setattr(db, "DB_PATH", path)

    # Initialize the temporary database
    with closing(sqlite3.connect(path)) as conn:

        conn.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )

    return path
